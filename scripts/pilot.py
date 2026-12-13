"""Owner-side Quick Tunnel supervisor. No trading commands or cloud credentials."""
import hashlib
import html
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PRIVATE=ROOT/'.secrets/pilot'
ART=ROOT/'artifacts'
STATUS=ART/'pilot-status.json'
HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)

class RecoverablePilotError(RuntimeError):pass

def tunnel_invalid(log):
    """Only a rejection newer than a successful registration invalidates it."""
    bad=max(log.rfind('Tunnel not found'),log.rfind('tunnel not found'))
    return bad>=0 and bad>log.rfind('Registered tunnel connection')

def public_login_healthy(origin):
    try:
        with urllib.request.urlopen(origin+'/login',timeout=8) as response:
            return response.status==200 and 'login-form' in response.read(65536).decode('utf-8',errors='replace')
    except Exception:return False


def local_runtime_status(origin):
    try:
        with urllib.request.urlopen(origin+'/status',timeout=4) as response:
            value=json.loads(response.read(4096))
            return value if value.get('state') in ('starting','ready','delayed','failed') else None
    except Exception:return None


def runtime_capture_state(value):
    if not value:return 'reconnecting',False,'Local service unavailable'
    if value['state']=='starting':return 'starting',False,'Loading market archive'
    if value['state']=='ready':return 'running',True,None
    if value['state']=='delayed':return 'delayed',False,'Market processing heartbeat delayed'
    return 'failed',False,'Market runtime failed'

def status(**values):
    values.update(updated=time.time())
    temporary=STATUS.with_suffix('.tmp')
    temporary.write_text(json.dumps(values,indent=2),encoding='utf-8')
    for attempt in range(20):
        try:
            temporary.replace(STATUS)
            break
        except PermissionError:
            if attempt==19:raise
            time.sleep(.1)

def worker_ids(parent):
    script=f"Get-CimInstance Win32_Process | Where-Object {{ $_.ParentProcessId -eq {parent} -and $_.CommandLine -like '*mt5_demo_collector.py*' }} | Select-Object -ExpandProperty ProcessId"
    result=subprocess.run(['powershell','-NoProfile','-Command',script],capture_output=True,text=True,creationflags=HIDDEN)
    return [int(s) for s in result.stdout.split() if s.isdigit()]

def stop_process(process):
    if process and process.poll() is None:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)

def delivery_mode(config):
    mode=config.get('gateway_mode','cloudflare_email')
    if mode not in ('app_login','cloudflare_email'):
        raise RuntimeError('Unknown pilot gateway mode; stopped.')
    return mode


def write_origin(origin):
    if not re.fullmatch(r'https://[a-z0-9-]+\.trycloudflare\.com',origin):
        raise RuntimeError('Invalid managed temporary origin')
    target=PRIVATE/'public-origin.txt'
    temporary=target.with_suffix('.tmp')
    temporary.write_text(origin,encoding='utf-8')
    temporary.replace(target)


def publish_link(origin,local,gateway):
    note='Sign in with your owner-granted Observatory account. The chart and data APIs require authentication.' if gateway=='app_login' else 'Use your invited email for the Cloudflare PIN gate, then your Observatory account.'
    page=f'<!doctype html><html><head><meta charset="utf-8"><title>Pilot link</title></head><body><h1>Private Observatory demo</h1><p><a href="{html.escape(origin)}">{html.escape(origin)}</a></p><p>{note}</p><p>Owner on this PC: <a href="{local}/owner">Manage access locally</a>.</p><p>Keep this laptop awake and online. Tunnel recovery keeps market capture running; a temporary address may change. Check pilot-status.json for the current link.</p></body></html>'
    (ART/'pilot-link.html').write_text(page,encoding='utf-8')

def run_named(config, origin):
    """Use the owner-installed Windows connector; supervise only the app."""
    if origin!='https://app.candlex.world':
        raise RuntimeError('Unexpected permanent application origin')
    port=int(config['port']);local=f'http://127.0.0.1:{port}'
    if not 1024<=port<=65535:raise RuntimeError('Invalid local port')
    sys.path.insert(0,str(ROOT))
    from gold_observatory.access import AccessStore
    store=AccessStore(str(PRIVATE/'access.sqlite3'))
    try:
        if not store.has_owner():raise RuntimeError('No enabled pilot owner')
    finally:store.close()
    app=None;attempt=0
    values=dict(state='starting',supervisor_pid=os.getpid(),port=port,
                email_gate=False,application_login=True,url=origin,tunnel_mode='named_service')
    env={**os.environ,'GOLD_ACCESS_MODE':'private','GOLD_ACCESS_ORIGIN':origin,
         'GOLD_ACCESS_LOCAL_ORIGIN':local,'GOLD_ACCESS_DB':str(PRIVATE/'access.sqlite3'),
         'GOLD_WORKSPACE_LABEL':config['workspace'],'GOLD_LIVE_TRANSPORT':'poll'}
    env.pop('GOLD_ACCESS_ORIGIN_FILE',None);env.pop('GOLD_OFFLINE',None)
    try:
        with (ART/'pilot-app.log').open('a',encoding='utf-8') as app_log:
            while True:
                app=subprocess.Popen([sys.executable,'-m','gold_observatory','serve','--port',str(port)],
                                     cwd=ROOT,env=env,stdout=app_log,stderr=app_log,creationflags=HIDDEN)
                values.update(state='starting',app_pid=app.pid,capture_running=False,retry_attempt=attempt)
                status(**values)
                deadline=time.monotonic()+900
                while app.poll() is None and time.monotonic()<deadline:
                    ready=local_runtime_status(local)
                    if ready and ready['state'] in ('ready','failed'):break
                    values.update(state='starting',capture_running=False,error='Loading market archive')
                    status(**values)
                    time.sleep(2)
                ready=local_runtime_status(local)
                if app.poll() is None and ready and ready['state']=='ready':
                    publish_link(origin,local,'app_login')
                    failures=0
                    while app.poll() is None:
                        health=local_runtime_status(local)
                        healthy=bool(health and (health['state']=='ready' or health['state']=='delayed' and (health.get('processing_age_s') or 0)<60))
                        failures=0 if healthy else failures+1
                        state,capture,error=runtime_capture_state(health)
                        values.update(state=state,capture_running=capture,error=error)
                        status(**values)
                        if failures>=3:break
                        time.sleep(10)
                for pid in worker_ids(app.pid):
                    subprocess.run(['powershell','-NoProfile','-Command',f'Stop-Process -Id {pid} -ErrorAction SilentlyContinue'],creationflags=HIDDEN,capture_output=True)
                stop_process(app);app=None;attempt+=1
                values.update(state='reconnecting',capture_running=False,error='Restarting local app',retry_attempt=attempt)
                status(**values);time.sleep(5)
    finally:
        stop_process(app)


def main():
    ART.mkdir(exist_ok=True)
    config=json.loads((PRIVATE/'config.json').read_text(encoding='utf-8-sig'))
    named_origin=PRIVATE/'named-origin.txt'
    if named_origin.exists():
        return run_named(config,named_origin.read_text(encoding='utf-8').strip())
    gateway=delivery_mode(config)
    emails=config['allowed_emails']
    if len(emails)!=2 or len(set(emails))!=2 or any(not re.fullmatch(r'[a-z0-9._+\-]+@[a-z0-9.\-]+\.[a-z]{2,}',e) for e in emails):
        raise RuntimeError('Pilot requires the two exact invited emails.')
    port=int(config['port']);local=f'http://127.0.0.1:{port}'
    if not 1024<=port<=65535:raise RuntimeError('Invalid local port')
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',port))==0:raise RuntimeError('Origin port occupied; no tunnel was started. Use Start-Pilot.cmd.')
    # A verified connector and existing owner are mandatory before exposure.
    sys.path.insert(0,str(ROOT))
    from gold_observatory.access import AccessStore
    store=AccessStore(str(PRIVATE/'access.sqlite3'))
    try:
        if not store.has_owner():raise RuntimeError('No enabled pilot owner')
    finally:store.close()
    binary=ROOT/'.tools/cloudflared.exe'
    release=json.loads((ROOT/'.tools/cloudflared-release.json').read_text(encoding='utf-8-sig'))
    if hashlib.sha256(binary.read_bytes()).hexdigest()!=release['sha256']:raise RuntimeError('Connector checksum changed; stopped.')
    help_text=subprocess.run([str(binary),'tunnel','--help'],capture_output=True,text=True,creationflags=HIDDEN,check=True).stdout
    if gateway=='cloudflare_email' and '--allowed-mail' not in help_text:raise RuntimeError('This connector cannot enforce the required email gate.')
    tunnel=app=None;origin=None
    values={'state':'starting','supervisor_pid':os.getpid(),'port':port,'email_gate':gateway=='cloudflare_email','application_login':True}
    status(**values)
    try:
        # Create a separate explicit empty config so an unrelated installed
        # Cloudflare configuration cannot select another tunnel/ingress policy.
        empty=PRIVATE/'quick-empty.yml';empty.write_text('{}\n',encoding='utf-8')
        command=[str(binary),'tunnel','--config',str(empty),'--no-autoupdate','--url',local,
                 '--metrics','127.0.0.1:0','--protocol','http2','--loglevel','info',
                 '--management-diagnostics=false']
        if gateway=='cloudflare_email':
            for email in emails:command+=['--allowed-mail',email]
        with (ART/'pilot-app.log').open('a',encoding='utf-8') as app_log:
            tunnel_env={k:v for k,v in os.environ.items() if not k.startswith('TUNNEL_') and k not in ('TIINGO_API_KEY','NO_TLS_VERIFY')}
            attempt=0
            while True:
                try:
                    origin=None
                    with (ART/'pilot-tunnel.log').open('w',encoding='utf-8') as tunnel_log:
                        tunnel=subprocess.Popen(command,cwd=ROOT,env=tunnel_env,stdout=tunnel_log,stderr=tunnel_log,creationflags=HIDDEN)
                        values.update(tunnel_pid=tunnel.pid,state='reconnecting' if app else 'starting');status(**values)
                        deadline=time.monotonic()+90
                        while time.monotonic()<deadline:
                            if tunnel.poll() is not None:raise RecoverablePilotError('Connector exited before a URL was ready.')
                            log=(ART/'pilot-tunnel.log').read_text(encoding='utf-8',errors='replace')
                            match=re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',log)
                            if match:origin=match.group();break
                            time.sleep(.5)
                        if not origin:raise RecoverablePilotError('No temporary URL returned; waiting for connectivity.')
                        write_origin(origin)
                        if app is None or app.poll() is not None:
                            if app:
                                for pid in worker_ids(app.pid):
                                    subprocess.run(['powershell','-NoProfile','-Command',f'Stop-Process -Id {pid} -ErrorAction SilentlyContinue'],creationflags=HIDDEN,capture_output=True)
                            env={**os.environ,'GOLD_ACCESS_MODE':'private','GOLD_ACCESS_ORIGIN':origin,
                                 'GOLD_ACCESS_ORIGIN_FILE':str(PRIVATE/'public-origin.txt'),
                                 'GOLD_ACCESS_LOCAL_ORIGIN':local,'GOLD_ACCESS_DB':str(PRIVATE/'access.sqlite3'),
                                 'GOLD_WORKSPACE_LABEL':config['workspace'],'GOLD_LIVE_TRANSPORT':'poll'}
                            env.pop('GOLD_OFFLINE',None)
                            app=subprocess.Popen([sys.executable,'-m','gold_observatory','serve','--port',str(port)],cwd=ROOT,env=env,stdout=app_log,stderr=app_log,creationflags=HIDDEN)
                        values.update(app_pid=app.pid,url=origin);status(**values)
                        deadline=time.monotonic()+600
                        while time.monotonic()<deadline:
                            if app.poll() is not None:raise RecoverablePilotError('Private app exited during startup; restarting.')
                            try:
                                with urllib.request.urlopen(local+'/login',timeout=2) as response:
                                    if response.status==200:break
                            except Exception:pass
                            time.sleep(1)
                        else:
                            for pid in worker_ids(app.pid):
                                subprocess.run(['powershell','-NoProfile','-Command',f'Stop-Process -Id {pid} -ErrorAction SilentlyContinue'],creationflags=HIDDEN,capture_output=True)
                            stop_process(app);app=None
                            raise RecoverablePilotError('Private app unresponsive; restarting local server.')
                        publish_link(origin,local,gateway)
                        values.update(state='running',error=None,retry_attempt=attempt);status(**values)
                        next_probe=time.monotonic()+30;failures=0
                        while app.poll() is None and tunnel.poll() is None:
                            time.sleep(2)
                            if time.monotonic()<next_probe:continue
                            next_probe=time.monotonic()+30
                            if not public_login_healthy(local):
                                for pid in worker_ids(app.pid):
                                    subprocess.run(['powershell','-NoProfile','-Command',f'Stop-Process -Id {pid} -ErrorAction SilentlyContinue'],creationflags=HIDDEN,capture_output=True)
                                stop_process(app);app=None
                                raise RecoverablePilotError('Local login unresponsive; restarting local server.')
                            tail=(ART/'pilot-tunnel.log').read_text(encoding='utf-8',errors='replace')[-20000:]
                            if tunnel_invalid(tail):raise RecoverablePilotError('Temporary tunnel expired; rotating address, capture remains running.')
                            healthy=public_login_healthy(origin) if gateway=='app_login' else True
                            failures=0 if healthy else failures+1
                            values['state']='running' if healthy else 'reconnecting';status(**values)
                            if failures>=3:raise RecoverablePilotError('Public login unreachable; rotating tunnel, capture remains running.')
                        raise RecoverablePilotError('A pilot process stopped; recovering.')
                except RecoverablePilotError as error:
                    # A tunnel fault must not stop the app or its collectors.
                    stop_process(tunnel);tunnel=None;attempt+=1
                    values.update(state='reconnecting',error=str(error),retry_attempt=attempt,
                                  capture_running=bool(app and app.poll() is None));status(**values)
                    print('Recovering public access; healthy market capture stays running.',flush=True)
                    time.sleep(min(30,2**min(attempt,5)))
    except Exception as error:
        values.update(state='stopped',error=str(error));status(**values)
        raise
    finally:
        # Close public access before stopping capture. Stop known read-only
        # collector children too; never stop the MT5 desktop terminal.
        stop_process(tunnel)
        if app and app.poll() is None:
            for pid in worker_ids(app.pid):
                subprocess.run(['powershell','-NoProfile','-Command',f'Stop-Process -Id {pid} -ErrorAction SilentlyContinue'],creationflags=HIDDEN,capture_output=True)
        stop_process(app)

if __name__=='__main__':
    try:
        attempt=0
        while True:
            try:main()
            except RecoverablePilotError:
                attempt+=1
                values=json.loads(STATUS.read_text(encoding='utf-8-sig')) if STATUS.exists() else {}
                values.update(state='reconnecting',retry_attempt=attempt);status(**values)
                print('Pilot connection recovery scheduled; the temporary address may change.',flush=True)
                time.sleep(min(30,2**min(attempt,5)))
    except Exception as error:
        # Preflight errors must replace a stale link/status from an earlier run.
        if STATUS.exists():
            values=json.loads(STATUS.read_text(encoding='utf-8-sig'))
        else:values={}
        values.update(state='stopped',error=str(error));status(**values)
        raise
