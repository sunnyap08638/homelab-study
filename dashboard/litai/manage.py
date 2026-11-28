"""Offline initialization and password-encrypted, authenticated SQLite backups.

Run from dashboard/: python3 -m litai.manage --help
Never prints tokens, keys, passphrases or provider configuration.
"""
import argparse
import getpass
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
import zipfile

MAGIC = b'LITAI-BACKUP-1\0'
MAX_BACKUP = 64 * 1024 * 1024
DEFAULT_DATA = Path.home() / '.local/share/litai'
DEFAULT_CONFIG = Path.home() / '.config/homelab-dashboard/litai'


def private_write(path, content):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(content)


def init(config):
    from cryptography.fernet import Fernet
    config.mkdir(parents=True, exist_ok=True, mode=0o700)
    if config.is_symlink():
        raise ValueError('Configuration directory must not be a symlink.')
    os.chmod(config, 0o700)
    if not (config/'token.key').exists():
        private_write(config/'token.key', Fernet.generate_key()+b'\n')
    if not (config/'providers.json').exists():
        private_write(config/'providers.json', json.dumps({'gmail':{'client_id':'','client_secret':''},
            'microsoft':{'client_id':'','client_secret':''},'twelve_key':'',
            'twelve_display_rights_confirmed':False,'tomtom_key':'','youtube_key':''},indent=2).encode()+b'\n')


def derive(password, salt):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    if len(password) < 16:
        raise ValueError('Use a unique backup passphrase of at least sixteen characters.')
    return Scrypt(salt=salt,length=32,n=2**17,r=8,p=1).derive(password.encode())


def backup(data, config, destination, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not (data/'litai.sqlite3').is_file():
        raise ValueError('No existing Litai database to back up.')
    for name in ('token.key','providers.json'):
        p=config/name
        if not p.is_file() or p.is_symlink() or p.stat().st_mode & 0o077:
            raise ValueError('Initialize private configuration files before backup.')
    # SQLite online backup API takes a consistent snapshot without stopping the service.
    with TemporaryDirectory(prefix='litai-backup-') as temp:
        snapshot=Path(temp)/'litai.sqlite3'
        with sqlite3.connect('file:'+str(data/'litai.sqlite3')+'?mode=ro',uri=True) as source, sqlite3.connect(snapshot) as target:
            source.backup(target)
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            z.write(snapshot,'litai.sqlite3')
            for name in ('token.key','providers.json'):z.write(config/name,name)
        plaintext=archive.getvalue()
    if len(plaintext)>MAX_BACKUP:
        raise ValueError('Backup exceeds 64 MiB; reduce retained data first.')
    salt,nonce=secrets.token_bytes(32),secrets.token_bytes(12)
    encrypted=AESGCM(derive(password,salt)).encrypt(nonce,plaintext,MAGIC)
    private_write(destination,MAGIC+salt+nonce+encrypted)


def restore(archive, data, config, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if archive.stat().st_size>MAX_BACKUP+100:
        raise ValueError('Backup is too large.')
    blob=archive.read_bytes()
    if not blob.startswith(MAGIC):
        raise ValueError('Unknown backup format.')
    i=len(MAGIC)
    try:
        plaintext=AESGCM(derive(password,blob[i:i+32])).decrypt(blob[i+32:i+44],blob[i+44:],MAGIC)
    except Exception:
        raise ValueError('Backup authentication failed. Check passphrase and file integrity.') from None
    for directory in (data,config):
        if directory.is_symlink() or directory.exists() and any(directory.iterdir()):
            raise ValueError('Restore requires empty data and configuration directories. Move old directories aside first.')
    with zipfile.ZipFile(io.BytesIO(plaintext)) as z:
        if set(z.namelist())!={'litai.sqlite3','token.key','providers.json'} or sum(x.file_size for x in z.infolist())>MAX_BACKUP:
            raise ValueError('Invalid backup contents.')
        contents={name:z.read(name) for name in z.namelist()}
    if not contents['litai.sqlite3'].startswith(b'SQLite format 3\0'):
        raise ValueError('Invalid database snapshot.')
    for directory in (data,config):
        directory.mkdir(mode=0o700,parents=True,exist_ok=True);os.chmod(directory,0o700)
    private_write(data/'litai.sqlite3',contents['litai.sqlite3'])
    for name in ('token.key','providers.json'):private_write(config/name,contents[name])


def notification_status(data,config):
    """Only safe briefing data: no email text, OAuth values or route coordinates."""
    from .service import Litai
    snapshot=Litai(data,config).snapshot()
    email=[]
    for source in snapshot['sections']['email']:
        email.append({'state':source['state'],'updated':source['updated'],
            'messages':len(source['items']),
            'needs_attention':sum(x.get('group')=='needs attention' for x in source['items'])})
    agenda=snapshot['agenda']
    safe_agenda={k:agenda[k] for k in ('day','timezone','assignments','classes_state','classes_updated','classes_error','summary_kind','message')}
    safe_agenda['events']=[{k:x[k] for k in ('title','start','end','all_day','source','url')} for x in agenda['events']]
    safe_agenda['sources']=[{k:x[k] for k in ('state','updated','error')} for x in agenda['sources']]
    return {'generated':snapshot['now'],'agenda':safe_agenda,'email_counts_only':email,'market':snapshot['sections']['stocks'],
        'holdings_position_count':len(snapshot['holdings']['positions']['items']),
        'holdings_state':snapshot['holdings']['positions']['state'],
        'classes':{**{k:snapshot['classes'][k] for k in ('connected','state','updated','error','briefing','summary_kind')},
                   **{k:[{field:x[field] for field in ('id','title','course','due','url')} for x in snapshot['classes'][k]] for k in ('upcoming','overdue','changes')}},
        'daily_holdings':snapshot['holdings']['daily'],'news':snapshot['sections']['news'],
        'traffic':snapshot['sections']['traffic'],'robinhood_server_connected':snapshot['market']['connected']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=DEFAULT_DATA)
    p.add_argument('--config',type=Path,default=DEFAULT_CONFIG)
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('init')
    sub.add_parser('notification-status')
    imported=sub.add_parser('import-robinhood');imported.add_argument('file',type=Path);imported.add_argument('--briefing',action='store_true')
    b=sub.add_parser('backup');b.add_argument('file',type=Path)
    r=sub.add_parser('restore');r.add_argument('file',type=Path);r.add_argument('--confirm-service-stopped',action='store_true',required=True)
    args=p.parse_args()
    try:
        if args.command=='notification-status':
            print(json.dumps(notification_status(args.data,args.config)))
            return
        if args.command=='init':
            init(args.config)
        elif args.command=='import-robinhood':
            from .store import Store
            from .robinhood import import_snapshot
            if args.file.stat().st_size>1_000_000:raise ValueError('Snapshot file is too large.')
            payload=json.loads(args.file.read_text());store=Store(args.data)
            count=import_snapshot(store,payload)
            from .holdings import import_holdings
            from .store import Vault
            from .net import Transport
            positions=import_holdings(store,Vault(args.config/'token.key'),payload,briefing=args.briefing,http=Transport())
            print('Imported real Robinhood snapshot:',count,'watchlist items,',positions,'positions; automatic server refresh requires separate OAuth.')
        else:
            password=getpass.getpass('Backup passphrase (at least 16 characters): ')
            if args.command=='backup':
                if password!=getpass.getpass('Repeat backup passphrase: '):
                    raise ValueError('Passphrases did not match.')
                backup(args.data,args.config,args.file,password)
            else:
                restore(args.file,args.data,args.config,password)
        print('Litai '+args.command+' completed. Secrets were not printed.')
    except (OSError, ValueError, sqlite3.Error, zipfile.BadZipFile) as error:
        # Known validation messages never contain credentials; OS exceptions are suppressed.
        raise SystemExit(str(error) if type(error) is ValueError else 'Operation failed. Check paths, permissions and available disk space.')


if __name__=='__main__':main()
