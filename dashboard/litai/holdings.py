"""Read-only portfolio snapshots and factual daily news/filings briefings."""
from datetime import datetime, timedelta
import hashlib
import re
import secrets
import time
from urllib.parse import urlencode

from .net import ProviderError
from .providers import News
from .robinhood import SYMBOL, equity, crypto_quote, number


def catalog(store,vault):
    value=store.get('rh_accounts')
    return vault.open(value) if value else []


def update_catalog(store,vault,accounts):
    previous={a['account_number']:a['id'] for a in catalog(store,vault)}
    output=[]
    for a in accounts:
        if (not isinstance(a,dict) or a.get('deactivated') or a.get('permanently_deactivated')
                or a.get('state')!='active'):
            continue
        number_=str(a.get('account_number',''))
        if not re.fullmatch(r'[A-Za-z0-9]{5,32}',number_):continue
        label=(str(a.get('nickname') or a.get('brokerage_account_type') or 'Account')[:80]+
               ' · ••••'+number_[-4:])
        output.append({'id':previous.get(number_) or secrets.token_hex(16),'label':label,
            'account_number':number_,'rhs_account_number':str(a.get('rhs_account_number','')),
            'crypto':bool(a.get('rhc_account_number')),'options':a.get('option_level') in ('option_level_2','option_level_3'),
            'default':bool(a.get('is_default'))})
    store.put('rh_accounts',vault.seal(output))
    return output


def selected(store,vault):
    encrypted=store.get('holdings_selection')
    if not encrypted:return []
    choice=vault.open(encrypted);accounts=catalog(store,vault)
    if choice.get('mode')=='all':return accounts
    return [a for a in accounts if a['account_number'] in choice.get('account_numbers',[])]


def public_status(store,vault):
    accounts=catalog(store,vault)
    chosen={a['id'] for a in selected(store,vault)}
    return {'accounts':[{'id':a['id'],'label':a['label'],'default':a['default']} for a in accounts],
            'selected':[a['id'] for a in accounts if a['id'] in chosen],
            'selection_required':not bool(chosen),'daily_time':'06:00',
            'policy':'Read-only holdings, quotes, publisher news and SEC filing indexes. No trade or account changes.'}


def select_accounts(store,vault,body):
    if not isinstance(body,dict) or set(body)!={'accounts'} or not isinstance(body['accounts'],list):
        raise ValueError('Choose the accounts to monitor.')
    accounts=catalog(store,vault);by_id={a['id']:a for a in accounts}
    if len(body['accounts'])>20 or any(not isinstance(i,str) or i not in by_id for i in body['accounts']):
        raise ValueError('Choose only accounts returned by your connected Robinhood profile.')
    store.put('holdings_selection',vault.seal({'mode':'explicit',
        'account_numbers':[by_id[i]['account_number'] for i in body['accounts']]}))
    with store.db() as db:
        db.execute("DELETE FROM cache WHERE key IN ('robinhood:holdings','robinhood:daily')")


def pages(client,name,arguments,key):
    output=[];seen=set()
    for _ in range(10):
        result=client.call(name,arguments)
        output.extend(result.get(key) or [])
        cursor=result.get('next')
        if not cursor:return output
        if not isinstance(cursor,str) or len(cursor)>4096 or cursor in seen:
            raise ProviderError()
        seen.add(cursor);arguments={**arguments,'cursor':cursor}
    raise ValueError('Holdings pagination exceeded the safe bound; previous complete snapshot retained.')


def positions(client,accounts,zone):
    items=[]
    for a in accounts:
        for p in pages(client,'get_equity_positions',{'account_number':a['account_number']},'positions'):
            quantity=number(p.get('quantity'));symbol=p.get('symbol','')
            if quantity and SYMBOL.fullmatch(symbol):
                items.append({'id':a['id']+':equity:'+symbol,'account':a['label'],'symbol':symbol,
                    'asset_type':'equity','quantity':quantity,'position_type':p.get('type','long'),
                    'average_cost':number(p.get('average_buy_price')),'published':time.time()})
        if a['crypto']:
            for p in pages(client,'get_crypto_positions',{'rhs_account_number':a['rhs_account_number']},'results'):
                currency=p.get('currency') or {};quantity=number(p.get('quantity'));symbol=currency.get('code','')
                if quantity and currency.get('type')=='cryptocurrency' and SYMBOL.fullmatch(symbol):
                    items.append({'id':a['id']+':crypto:'+symbol,'account':a['label'],'symbol':symbol,
                        'asset_type':'crypto','quantity':quantity,'position_type':'long','published':time.time()})
        if a['options']:
            for p in pages(client,'get_option_positions',{'account_number':a['account_number'],'nonzero':True},'positions'):
                quantity=number(p.get('quantity'));symbol=p.get('chain_symbol','')
                if quantity and SYMBOL.fullmatch(symbol):
                    items.append({'id':a['id']+':option:'+str(p.get('option_id','')),'account':a['label'],
                        'symbol':symbol,'asset_type':'option','quantity':quantity,'position_type':p.get('type'),
                        'average_cost_per_contract':number(p.get('average_price')), 'expiration':p.get('expiration_date'),
                        'contract_suffix':str(p.get('option_id',''))[-8:], 'published':time.time(),
                        'pending':{k: v for k,v in p.items() if k.startswith('pending_') and number(v)}})
    if len(items)>300:raise ValueError('Too many holdings for a bounded complete snapshot.')
    eq_symbols=list(dict.fromkeys(p['symbol'] for p in items if p['asset_type'] in ('equity','option')))
    quotes={}
    for offset in range(0,len(eq_symbols),20):
        for row in client.call('get_equity_quotes',{'symbols':eq_symbols[offset:offset+20]}).get('results') or []:
            q=equity(row);quotes['equity:'+q['symbol']]=q
    cryptos=list(dict.fromkeys(p['symbol']+'-USD' for p in items if p['asset_type']=='crypto'))
    if cryptos:
        for row in client.call('get_crypto_quotes',{'symbols':cryptos,'timezone':zone}).get('results') or []:
            q=crypto_quote(row,zone);quotes['crypto:'+q['symbol']]=q
    for item in items:
        key=('crypto:' if item['asset_type']=='crypto' else 'equity:')+item['symbol']
        item['quote']=quotes.get(key)
        # An underlying equity quote is not an option-contract valuation.
        if item['asset_type']!='option' and item['quote'] and item['quote']['price'] is not None:
            item['estimated_value']=item['quantity']*item['quote']['price']
    return items


def filing_link(filing):
    cik=str(filing.get('cik',''));accession=str(filing.get('accession_number',''))
    if re.fullmatch(r'\d{1,12}',cik) and re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession):
        return f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace("-", "")}/{accession}-index.html'
    return 'https://www.sec.gov/edgar/search/'


def daily(client,http,items,zone):
    from zoneinfo import ZoneInfo
    now=datetime.now(ZoneInfo(zone));symbols=list(dict.fromkeys(p['symbol'] for p in items))
    # Bounded coverage is disclosed rather than silently presented as exhaustive.
    covered=symbols[:100];news=[];filings=[];issues=[];seen=set()
    for symbol in covered:
        try:
            feed={'name':'Yahoo Finance · '+symbol,'url':'https://feeds.finance.yahoo.com/rss/2.0/headline?'+
                  urlencode({'s':symbol,'region':'US','lang':'en-US'}),'section':'world'}
            for story in News(http).feed(feed)[:3]:
                if story['id'] in seen:continue
                seen.add(story['id']);news.append({**story,'symbol':symbol})
        except Exception:
            issues.append(symbol+': company news unavailable')
        # Equity/option underlyings have SEC filings; crypto does not get a fabricated filing query.
        if any(p['symbol']==symbol and p['asset_type'] in ('equity','option') for p in items):
            try:
                result=client.call('get_sec_filing_index',{'symbol':symbol,'since':(now-timedelta(days=7)).date().isoformat(),
                    'form_type':['8-K','10-K','10-Q','6-K','20-F']})
                for f in (result.get('filings') or [])[:5]:
                    filings.append({'symbol':symbol,'form':str(f.get('form_type',''))[:20],
                        'date':str(f.get('date_filed',''))[:20],'description':str(f.get('description',''))[:250],
                        'url':filing_link(f),'source':'SEC filing index via Robinhood'})
                if result.get('next'):issues.append(symbol+': additional filings exist beyond this brief')
            except Exception:
                issues.append(symbol+': filing index unavailable')
    movers=[]
    for symbol in symbols:
        quote=next((p.get('quote') for p in items if p['symbol']==symbol and p.get('quote')),None)
        if quote and quote.get('percent_change') is not None:
            movers.append({'symbol':symbol,'percent_change':quote['percent_change'],
                'price':quote['price'],'published':quote['published'],'basis':quote.get('change_basis','previous close')})
    movers.sort(key=lambda q:abs(q['percent_change']),reverse=True)
    return {'id':now.date().isoformat(),'day':now.date().isoformat(),'generated':time.time(),
        'headline':f'{len(items)} active positions across {len(set(p["account"] for p in items))} accounts.',
        'movers':movers[:10],'news':news[:60],'filings':filings[:60],'issues':issues,
        'coverage':f'News/filings checked for {len(covered)} of {len(symbols)} unique held symbols; '
                   'publisher coverage may be incomplete. At most three stories per symbol and sixty total are shown. Recent filings cover seven calendar days.',
        'summary_kind':'Factual briefing assembled from source data; not an AI recommendation'}


class ExportClient:
    """Consume the exact real read results exported by Codex; never invent missing results."""
    def __init__(self,payload):self.payload=payload
    def call(self,name,args=None):
        args=args or {}
        if name=='get_sec_filing_index':
            result=self.payload.get('filings',{}).get(args['symbol'])
            if result is None:raise ProviderError()
            return result
        if name=='get_equity_quotes':
            return {'results':[q for q in self.payload.get('equities',{}).get('results',[])
                if (q.get('quote') or {}).get('symbol') in args['symbols']]}
        if name=='get_crypto_quotes':
            requested={s.replace('-','') for s in args['symbols']}
            return {'results':[q for q in self.payload.get('crypto',{}).get('results',[]) if q.get('symbol','').replace('-','') in requested]}
        kind={'get_equity_positions':'equity','get_crypto_positions':'crypto','get_option_positions':'option'}.get(name)
        if not kind:raise ValueError('Read operation not allowed in export adapter.')
        account=args.get('account_number')
        if not account:
            account=next((a['account_number'] for a in self.payload.get('holdings',{}).get('accounts',[])
                if a['rhs_account_number']==args.get('rhs_account_number')),None)
        row=next((x for x in self.payload.get('holdings',{}).get('positions',[]) if x['account']==account and x['kind']==kind),None)
        if row is None:raise ProviderError()
        if row['data'].get('next'):raise ValueError('Finish every positions page before importing a snapshot.')
        return row['data']


def import_holdings(store,vault,payload,*,briefing=False,http=None):
    raw=payload.get('holdings')
    if not raw:return 0
    if raw.get('selection')!='all':raise ValueError('Snapshot account monitoring scope must be explicit.')
    update_catalog(store,vault,raw.get('accounts',[]))
    store.put('holdings_selection',vault.seal({'mode':'all'}))
    selected_=selected(store,vault)
    client=ExportClient(payload)
    items=positions(client,selected_,'America/New_York')
    for item in items:
        item['published']=payload['retrieved_at']
        if item.get('quote'):item['quote']['retrieved']=payload['retrieved_at']
    store.save_cache('robinhood:holdings',vault.seal(items))
    if briefing:
        if http is None:raise ValueError('A secure news transport is required for a briefing.')
        report=daily(client,http,items,'America/New_York')
        store.save_cache('robinhood:daily',vault.seal([report]))
    return len(items)
