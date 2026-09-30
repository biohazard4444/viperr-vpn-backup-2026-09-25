"""Deploy verified admin image, preserve operational values, keep old container for rollback.
Run on NL as root. Rollback: python3 <this-file> --rollback <backup-directory>.
No runtime env or secrets are printed; all snapshots are root-only.
"""
import datetime,json,os,pathlib,shutil,subprocess,sys,time
NAME='remnawave_bot'
IMAGE='viperr/bedolaga-bot:admin-repair-20261001'
SOURCE=pathlib.Path('/opt/viperr/admin-repair-candidate')
PATCHES='''app/handlers/admin/pricing.py app/handlers/admin/blacklist.py
app/handlers/admin/bot_configuration.py app/handlers/admin/payments.py
app/handlers/admin/monitoring.py app/handlers/admin/servers.py
app/services/system_settings_service.py app/services/admin_notification_service.py
app/services/payment_verification_service.py app/localization/locales/ru.json'''.split()

def docker(*args):
 return subprocess.check_output(['docker',*args],text=True).strip()

def restore(backup):
 meta=json.loads((backup/'deployment.json').read_text())
 if docker('ps','-aq','--filter','name=^/'+NAME+'$'):
  docker('rm','-f',NAME)
 for rel in meta['patched']:
  shutil.copy2(backup/'files'/rel,pathlib.Path('/opt/bedolaga-bot')/rel)
 docker('rename',meta['old_name'],NAME)
 docker('start',NAME)
 print('Restored previous bot container; database payments retained.')

def main():
 os.umask(0o077)
 if len(sys.argv)>1 and sys.argv[1]=='--rollback':
  backup=pathlib.Path(sys.argv[2]).resolve()
  assert str(backup).startswith('/root/viperr-backups/admin-deploy-')
  restore(backup);return
 assert all((SOURCE/p).is_file() for p in PATCHES)
 info=json.loads(docker('inspect',NAME))[0]
 assert info['State']['Running']
 assert info['Config']['Cmd']==['python','main.py']
 assert not info['Config'].get('Entrypoint')
 assert not info['HostConfig'].get('Privileged')
 assert not info['HostConfig'].get('PortBindings')
 docker('image','inspect',IMAGE)
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
 backup=pathlib.Path('/root/viperr-backups/admin-deploy-'+stamp);backup.mkdir(mode=0o700)
 (backup/'container.json').write_text(json.dumps(info))
 dump=backup/'bot.dump'
 with dump.open('wb') as f:
  subprocess.run(['docker','exec','remnawave_bot_db','sh','-c','PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'],stdout=f,check=True)
 with dump.open('rb') as f:
  subprocess.run(['docker','exec','-i','remnawave_bot_db','pg_restore','-l'],stdin=f,stdout=subprocess.DEVNULL,check=True)
 for rel in PATCHES:
  dest=backup/'files'/rel;dest.parent.mkdir(parents=True,exist_ok=True)
  shutil.copy2(pathlib.Path('/opt/bedolaga-bot')/rel,dest);dest.chmod(0o600)
 docker('cp','/root/admin_migrate.py',NAME+':/tmp/admin_migrate.py')
 docker('exec','-w','/app',NAME,'python','/tmp/admin_migrate.py','--apply')
 docker('cp',NAME+':/tmp/admin-migration.json',str(backup/'migration.json'))
 migration=json.loads((backup/'migration.json').read_text())
 assert len(migration['keys'])==38
 env=[v for v in info['Config']['Env'] if v.split('=',1)[0] not in migration['keys']]
 assert not any('\n' in v or '\r' in v for v in env)
 envfile=backup/'runtime.env';envfile.write_text('\n'.join(env)+'\n');envfile.chmod(0o600)
 old_name=NAME+'_admin_before_'+stamp
 meta={'old_name':old_name,'patched':PATCHES,'image':IMAGE}
 (backup/'deployment.json').write_text(json.dumps(meta))
 shutil.copy2(__file__,backup/'deploy.py')
 args=['create','--name',NAME,'--restart',info['HostConfig']['RestartPolicy']['Name'] or 'unless-stopped',
       '--env-file',str(envfile),'--network',next(iter(info['NetworkSettings']['Networks']))]
 for m in info['Mounts']:
  assert m['Type']=='bind'
  if m['Destination'] in {'/app/'+p for p in PATCHES}:continue
  args += ['-v',m['Source']+':'+m['Destination']+':'+(m['Mode'] or 'rw')]
 for key,value in info['Config'].get('Labels',{}).items():args+=['--label',key+'='+value]
 if info['Config'].get('User'):args+=['--user',info['Config']['User']]
 if info['Config'].get('WorkingDir'):args+=['--workdir',info['Config']['WorkingDir']]
 args+=[IMAGE]
 print('Backup verified:',str(backup),flush=True)
 docker('stop',NAME);docker('rename',NAME,old_name)
 try:
  for rel in PATCHES:shutil.copy2(SOURCE/rel,pathlib.Path('/opt/bedolaga-bot')/rel)
  docker(*args)
  for network in list(info['NetworkSettings']['Networks'])[1:]:docker('network','connect',network,NAME)
  docker('start',NAME)
  for _ in range(90):
   state=json.loads(docker('inspect',NAME))[0]['State']
   if not state['Running']:raise RuntimeError('New bot stopped')
   if state.get('Health',{}).get('Status')=='healthy':
    print('Bot healthy. Rollback: python3 '+str(backup/'deploy.py')+' --rollback '+str(backup),flush=True)
    return
   time.sleep(1)
  raise RuntimeError('Health check timeout')
 except Exception:
  restore(backup)
  raise RuntimeError('Deployment failed; previous bot restored') from None

if __name__=='__main__':main()
