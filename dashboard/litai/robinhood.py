"""Official Robinhood MCP, with a fixed read-only allowlist and no generic tool proxy."""
from datetime import datetime
import math
import re
import time

from .net import ProviderError

ENDPOINT = 'https://agent.robinhood.com/mcp/trading'
TOKEN = 'https://api.robinhood.com/oauth2/token/'
AUTHORIZE = 'https://robinhood.com/oauth'
REGISTER = 'https://agent.robinhood.com/oauth/trading/register'
READ_TOOLS = frozenset({'get_accounts','get_watchlists','get_watchlist_items',
                        'get_equity_quotes','get_crypto_quotes','get_index_quotes','get_equity_positions',
                        'get_crypto_positions','get_option_positions','get_sec_filing_index'})
SYMBOL = re.compile(r'[A-Z0-9][A-Z0-9.:/_-]{0,24}')
UUID = re.compile(r'[0-9a-fA-F-]{36}')


def stamp(value):
    try:
        return datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()
    except (ValueError,TypeError,AttributeError):
        return 0


def number(value):
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):
        return None


def data(result):
    """Accept only returned structured/JSON data; never execute content or tool suggestions."""
    if not isinstance(result,dict) or result.get('isError'):
        raise ProviderError()
    if 'structuredContent' in result:
        payload=result['structuredContent']
    else:
        import json
        blocks=[x for x in result.get('content',[]) if x.get('type')=='text']
        if len(blocks)!=1:
            raise ProviderError()
        payload=json.loads(blocks[0]['text'])
    if not isinstance(payload,dict) or not isinstance(payload.get('data'),dict):
        raise ProviderError()
    return payload['data']


class Robinhood:
    def __init__(self,http,token,reserve=lambda:None):
        self.http,self.token,self.reserve=http,token,reserve
        self.session=None;self.counter=0

    def rpc(self,method,params=None,notification=False):
        if method not in ('initialize','notifications/initialized','tools/call'):
            raise ValueError('Robinhood protocol operation is not allowed.')
        if method=='tools/call' and (not isinstance(params,dict) or params.get('name') not in READ_TOOLS):
            raise ValueError('Robinhood tool is not allowed. This adapter is read-only.')
        self.reserve();self.counter+=1
        payload={'jsonrpc':'2.0','method':method}
        if not notification:payload['id']=self.counter
        if params is not None:payload['params']=params
        response,headers=self.http.request(ENDPOINT,hosts={'agent.robinhood.com'},payload=payload,
            bearer=self.token,mcp=True,session=self.session,accepted=(200,202),with_headers=True)
        if headers.get('mcp-session-id'):
            self.session=headers['mcp-session-id']
        if notification:return {}
        if not isinstance(response,dict) or response.get('id')!=self.counter or response.get('error'):
            raise ProviderError()
        return response.get('result',{})

    def start(self):
        result=self.rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},
            'clientInfo':{'name':'Litai read-only market watch','version':'1.0'}})
        if result.get('protocolVersion') not in ('2024-11-05','2025-03-26'):
            raise ProviderError()
        self.rpc('notifications/initialized',notification=True)

    def call(self,name,arguments=None):
        if name not in READ_TOOLS:
            raise ValueError('Robinhood tool is not allowed. This adapter is read-only.')
        return data(self.rpc('tools/call',{'name':name,'arguments':arguments or {}}))

    def lists(self):
        rows=self.call('get_watchlists').get('watchlists') or []
        return [{'id':x['id'],'name':str(x.get('display_name','Watchlist'))[:120],
                 'count':int(x.get('item_count',0))} for x in rows[:100]
                if isinstance(x,dict) and UUID.fullmatch(x.get('id',''))]

    def watch(self,list_id,zone):
        if not UUID.fullmatch(list_id):raise ValueError('Invalid Robinhood watchlist ID.')
        d=self.call('get_watchlist_items',{'list_id':list_id})
        items=d.get('items') or []
        if len(items)>30:raise ValueError('Choose a Robinhood watchlist with no more than 30 items.')
        items=[x for x in items if isinstance(x,dict) and isinstance(x.get('symbol'),str) and SYMBOL.fullmatch(x['symbol'])]
        results={}
        equities=[x['symbol'] for x in items if x.get('object_type')=='instrument']
        for offset in range(0,len(equities),20):
            response=self.call('get_equity_quotes',{'symbols':equities[offset:offset+20]})
            for row in response.get('results') or []:
                quote=row.get('quote') or {};symbol=quote.get('symbol')
                if symbol:results[symbol]=equity(row)
        crypto=[x['symbol'] if '-' in x['symbol'] else x['symbol']+'-USD' for x in items if x.get('object_type')=='currency_pair']
        if crypto:
            for q in self.call('get_crypto_quotes',{'symbols':crypto,'timezone':zone}).get('results') or []:
                results[q['symbol'].replace('-','').removesuffix('USD')]=crypto_quote(q,zone)
        indexes=[x['symbol'] for x in items if x.get('object_type')=='index']
        if indexes:
            response=self.call('get_index_quotes',{'symbols':indexes})
            for q in response.get('quotes') or []:results[q['symbol']]=index_quote(q)
            for q in response.get('restricted') or []:
                results[q['symbol']]={**base(q['symbol']), 'error':str(q.get('message','Index value unavailable.'))[:300]}
        output=[]
        for item in items:
            symbol=item['symbol'];entry=results.get(symbol)
            output.append(entry or {**base(symbol),'error':'This asset type or quote is unavailable through the read-only adapter.'})
        return str(d.get('display_name','Robinhood watchlist'))[:120],items,output


def base(symbol):
    return {'id':symbol,'symbol':symbol,'source':'Robinhood','currency':'USD','price':None,'change':None,
            'percent_change':None,'published':None,'retrieved':time.time(),'market_status':'unknown',
            'delay':'Cached Robinhood snapshot · use source timestamp; not a streaming quote'}


def equity(row):
    q=row.get('quote') or {};result=base(q.get('symbol',''))
    if q.get('has_traded') is not True or q.get('state')!='active':
        return {**result,'error':'Instrument has not traded or is not active; price withheld.'}
    regular=stamp(q.get('venue_last_trade_time'));extended=stamp(q.get('venue_last_non_reg_trade_time'))
    nonreg=extended>regular
    result.update(price=number(q.get('last_non_reg_trade_price') if nonreg else q.get('last_trade_price')),
                  published=q.get('venue_last_non_reg_trade_time') if nonreg else q.get('venue_last_trade_time'),
                  market_status='extended-session trade' if nonreg else 'regular-session trade')
    previous=number(q.get('adjusted_previous_close'))
    if previous and result['price'] is not None:
        result.update(change=round(result['price']-previous,6),percent_change=round((result['price']-previous)/previous*100,4))
    result['change_basis']='adjusted previous close'
    result['official_close']=(row.get('close') or {}).get('price')
    return result


def crypto_quote(q,zone):
    result=base(q['symbol'].replace('-','').removesuffix('USD'))
    price=number(q.get('mark_price'));bid=number(q.get('bid_price'));ask=number(q.get('ask_price'))
    if not price or not bid or not ask:
        candidates=[(stamp(q.get(k+'_time')),number(q.get(k+'_price'))) for k in ('bid','ask')]
        populated=[x for x in candidates if x[1] is not None and x[1]>0]
        price=max(populated,key=lambda x:x[0])[1] if populated else None
    previous=number(q.get('open_price'))
    result.update(price=price,published=q.get('updated_at'),market_status='24/7 crypto quote',
                  change_basis='midnight '+zone, routing=q.get('routing'))
    if previous and price is not None:
        result.update(change=round(price-previous,6),percent_change=round((price-previous)/previous*100,4))
    return result


def index_quote(q):
    result=base(q['symbol']);result.update(price=number(q.get('value')),published=q.get('venue_timestamp'),
        currency='index points',market_status=q.get('state') or 'index session unverified',
        change_basis='Daily change unavailable from this index endpoint')
    return result


def import_snapshot(store,payload):
    """Explicit offline import of real connector reads, always labeled snapshot until OAuth."""
    watch=payload.get('watchlist',{})
    if (not isinstance(watch,dict) or not UUID.fullmatch(watch.get('id',''))
            or not isinstance(watch.get('name'),str) or len(watch['name'])>120
            or not isinstance(watch.get('items'),list) or len(watch['items'])>30):
        raise ValueError('Invalid Robinhood watchlist snapshot.')
    retrieved=number(payload.get('retrieved_at'))
    if retrieved is None or not time.time()-86400<retrieved<=time.time()+60:
        raise ValueError('Robinhood snapshot must have a genuine recent retrieval timestamp.')
    quotes={}
    for row in payload.get('equities',{}).get('results',[]):
        item=equity(row);quotes[item['symbol']]=item
    for row in payload.get('crypto',{}).get('results',[]):
        item=crypto_quote(row,'America/New_York');quotes[item['symbol']]=item
    for row in payload.get('indices',{}).get('quotes',[]):
        item=index_quote(row);quotes[item['symbol']]=item
    output=[]
    for item in watch['items']:
        symbol=item.get('symbol')
        if not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol):raise ValueError('Invalid watchlist symbol.')
        row=quotes.get(symbol) or {**base(symbol),'error':'Quote not returned by Robinhood.'}
        row['retrieved']=retrieved
        output.append(row)
    if any(a['provider']=='robinhood' for a in store.accounts()):
        raise ValueError('A server Robinhood connection already exists; use its normal refresh.')
    store.put('market',{'provider':'robinhood','list_id':watch['id'],'name':watch['name']})
    store.put('rh_lists',[{'id':watch['id'],'name':watch['name'],'count':len(watch['items'])}])
    store.save_cache('robinhood:watch',output)
    return len(output)
