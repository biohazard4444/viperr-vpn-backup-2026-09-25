"""Deploy the admin user list / traffic visibility repair on the NL VPS.

Run as root. Rollback keeps the bot DB intact so payments and user changes survive.
Container inspect and runtime env are stored only in a root-only backup directory.
"""
import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

NAME = 'remnawave_bot'
IMAGE = 'viperr/bedolaga-bot:admin-traffic-details-20261002'
SOURCE = pathlib.Path('/opt/viperr/admin-traffic-details-candidate')
PATCH = 'app/handlers/admin/users.py'
PATCH_DEST = '/app/' + PATCH


def run(args, *, text=True, stdout=None):
    return subprocess.run(args, check=True, text=text, stdout=stdout)


def docker(*args):
    return subprocess.check_output(['docker', *args], text=True).strip()


def restore(backup):
    meta = json.loads((backup / 'deployment.json').read_text())
    if docker('ps', '-aq', '--filter', 'name=^/' + NAME + '$'):
        docker('rm', '-f', NAME)
    docker('rename', meta['old_name'], NAME)
    docker('start', NAME)
    print('Restored the previous bot container. Database changes were preserved.')


def main():
    os.umask(0o077)
    if len(sys.argv) > 1 and sys.argv[1] == '--rollback':
        backup = pathlib.Path(sys.argv[2]).resolve()
        if not str(backup).startswith('/root/viperr-backups/admin-traffic-details-'):
            raise SystemExit('Rollback path is outside the admin repair backups.')
        restore(backup)
        return

    assert (SOURCE / 'Dockerfile').is_file()
    assert (SOURCE / PATCH).is_file()
    info = json.loads(docker('inspect', NAME))[0]
    assert info['State']['Running']
    assert info['Config']['Cmd'] == ['python', 'main.py']
    assert not info['Config'].get('Entrypoint')
    assert not info['HostConfig'].get('Privileged')
    assert not info['HostConfig'].get('PortBindings')
    assert not any(m['Destination'] == PATCH_DEST for m in info['Mounts'])

    run(['docker', 'build', '-t', IMAGE, str(SOURCE)])
    docker('image', 'inspect', IMAGE)

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = pathlib.Path('/root/viperr-backups/admin-traffic-details-' + stamp)
    backup.mkdir(mode=0o700)
    (backup / 'container.json').write_text(json.dumps(info))
    (backup / 'container.json').chmod(0o600)

    # Save the exact source currently served by the live container.
    run(['docker', 'cp', NAME + ':' + PATCH_DEST, str(backup / 'users.py')])
    (backup / 'users.py').chmod(0o600)
    with (backup / 'bot.dump').open('wb') as dump:
        run(
            [
                'docker', 'exec', 'remnawave_bot_db', 'sh', '-lc',
                'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc',
            ],
            text=False,
            stdout=dump,
        )
    (backup / 'bot.dump').chmod(0o600)
    with (backup / 'bot.dump').open('rb') as dump:
        subprocess.run(
            ['docker', 'exec', '-i', 'remnawave_bot_db', 'pg_restore', '-l'],
            stdin=dump,
            stdout=subprocess.DEVNULL,
            check=True,
        )

    env = [item for item in info['Config']['Env'] if '\n' not in item and '\r' not in item]
    if len(env) != len(info['Config']['Env']):
        raise RuntimeError('Unsafe multiline value in container environment.')
    env_file = backup / 'runtime.env'
    env_file.write_text('\n'.join(env) + '\n')
    env_file.chmod(0o600)

    old_name = NAME + '_before_' + stamp
    (backup / 'deployment.json').write_text(json.dumps({'old_name': old_name, 'image': IMAGE}))
    (backup / 'deployment.json').chmod(0o600)
    shutil.copy2(__file__, backup / 'deploy.py')
    (backup / 'deploy.py').chmod(0o600)
    print('Verified rollback backup:', backup, flush=True)

    networks = list(info['NetworkSettings']['Networks'])
    args = [
        'create', '--name', NAME,
        '--restart', info['HostConfig']['RestartPolicy']['Name'] or 'unless-stopped',
        '--env-file', str(env_file), '--network', networks[0],
    ]
    for mount in info['Mounts']:
        assert mount['Type'] == 'bind'
        args += ['-v', mount['Source'] + ':' + mount['Destination'] + ':' + (mount['Mode'] or 'rw')]
    for key, value in info['Config'].get('Labels', {}).items():
        args += ['--label', key + '=' + value]
    if info['Config'].get('User'):
        args += ['--user', info['Config']['User']]
    if info['Config'].get('WorkingDir'):
        args += ['--workdir', info['Config']['WorkingDir']]
    args += [IMAGE, *info['Config']['Cmd']]

    docker('stop', NAME)
    docker('rename', NAME, old_name)
    try:
        docker(*args)
        for network in networks[1:]:
            docker('network', 'connect', network, NAME)
        docker('start', NAME)
        for _ in range(90):
            state = json.loads(docker('inspect', NAME))[0]['State']
            if not state['Running']:
                raise RuntimeError('New bot container stopped.')
            if state.get('Health', {}).get('Status') == 'healthy':
                print('Bot healthy. Rollback: python3 ' + str(backup / 'deploy.py') + ' --rollback ' + str(backup))
                return
            time.sleep(1)
        raise RuntimeError('Bot health check timed out.')
    except Exception:
        restore(backup)
        raise RuntimeError('Deployment failed; previous bot container restored.') from None


if __name__ == '__main__':
    main()
