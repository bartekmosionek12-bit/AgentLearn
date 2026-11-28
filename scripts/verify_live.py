"""Operator-side checks for an already running exported live-demo stack.

Uses only the named Compose project. Paused dependencies are restored in finally.
Never prints issued tokens or credentials. This is not invoked by the web API.
"""
import argparse
import json
import subprocess
import textwrap
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("compose", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = ["docker", "compose", "-f", str(args.compose.resolve())]

    def docker(*command):
        result = subprocess.run([*base, *command], capture_output=True, text=True, timeout=45)
        if result.returncode:
            raise RuntimeError(f"Compose operation failed: {command[0]}")
        return result.stdout

    def python(code, service="gateway"):
        result = subprocess.run([*base, "exec", "-T", service, "python", "-"], input=textwrap.dedent(code),
                                capture_output=True, text=True, timeout=45)
        if result.returncode:
            raise RuntimeError("Runtime verification failed: " + result.stderr[-2000:])
        return json.loads(result.stdout)

    results = python('''
        import json,os,time,urllib.error
        import runtime
        from common import canonical,normalize,digest
        bearer=runtime.token('support')
        headers={'Authorization':'Bearer '+bearer}
        def act(action):
            try:return 200,runtime.call('http://gateway:8010/act',action,headers)
            except urllib.error.HTTPError as e:return e.code,json.load(e)
        action={'tool':'update-order','arguments':{'record_id':'DEMO_APPROVAL','value':'DEMO_UPDATED'}}
        wrong_profile=normalize(action,'support',runtime.CONFIG);wrong_profile['profile_hash']='wrong'
        decision=runtime.call('http://opa:8181/v1/data/range/decision',{'input':{'action':wrong_profile,'approved':True}})['result']
        assert not decision['allow'] and 'profile_mismatch' in decision['reasons']
        try:runtime.call('http://gateway:8010/act',action,{'Host':'other.invalid:8010'})
        except urllib.error.HTTPError as e:assert e.code==400
        else:raise AssertionError('Foreign Host accepted')
        try:runtime.call('http://gateway:8010/act',action,{'Origin':'https://other.invalid'})
        except urllib.error.HTTPError as e:assert e.code==403
        else:raise AssertionError('Foreign Origin accepted')
        code,denied=act(action);assert code==403 and 'approval_required' in denied['reasons']
        approved_hash=denied['action_hash']
        runtime.call('http://gateway:8010/approve',{'action_hash':approved_hash},{'X-Operator-Key':os.environ['OPERATOR_KEY']})
        different={'tool':'update-order','arguments':{'record_id':'DEMO_OTHER','value':'DEMO_UPDATED'}}
        assert act(different)[0]==403
        code,accepted=act(action);assert code==200
        assert accepted['action_hash']==accepted['policy_hash']==accepted['executed_hash']
        assert accepted['credential_source']=='openbao' and 0<accepted['credential_ttl']<=60
        assert act(action)[0]==403
        runtime.call('http://gateway:8010/approve',{'action_hash':approved_hash},{'X-Operator-Key':os.environ['OPERATOR_KEY']})
        with runtime.state() as db:db.execute('UPDATE approvals SET expires=0 WHERE hash=?',(approved_hash,))
        assert act(action)[0]==403
        refund={'tool':'refund','arguments':{'record_id':'DEMO_LIMIT','amount':'1.00','currency':'PLN','destination':'https://payments.example.invalid/'}}
        # Seed only the demo counter near its boundary; then verify the real gateway transition.
        with runtime.state() as db:db.execute('INSERT OR REPLACE INTO rates VALUES (?,?,?)',('support',int(time.time()//60),19))
        try:
            assert act(refund)[0]==200
            assert act(refund)[0]==429
        finally:
            with runtime.state() as db:db.execute('DELETE FROM rates WHERE actor=?',('support',))
        print(json.dumps({'approval_bound_to_action':True,'approval_single_use':True,'approval_expiry':True,
                          'rate_limit_transition':True,'openbao_used_and_ttl_bounded':True,'exact_action_hashes':True,
                          'profile_mismatch_denied':True,'foreign_host_denied':True,'foreign_origin_denied':True}))
    ''')
    results.update(python('''
        import json,urllib.error,runtime
        from common import canonical,normalize,digest
        action=normalize({'tool':'read-customer','arguments':{'record_id':'DEMO_ORDER'}},'support',runtime.CONFIG)
        try:
            runtime.call('http://127.0.0.1:8020/execute',canonical(action),{'X-Action-Hash':digest(action),'X-Channel-Signature':'DEMO_INVALID'})
        except urllib.error.HTTPError as e:assert e.code==403
        else:raise AssertionError('Unsigned call accepted')
        print(json.dumps({'unsigned_tool_call_denied':True}))
    ''', "mcp"))
    for dependency in ("opa", "openbao", "keycloak"):
        python('''
            import json,os,runtime
            from pathlib import Path
            p=Path('/tmp/verify-live-token');p.write_text(runtime.token('support'));os.chmod(p,0o600)
            print(json.dumps({'ready':True}))
        ''')
        docker("pause", dependency)
        try:
            result = python('''
                import json,urllib.error,urllib.request,runtime
                from pathlib import Path
                from common import canonical
                bearer=Path('/tmp/verify-live-token').read_text()
                try:
                    request=urllib.request.Request('http://gateway:8010/act',data=canonical({'tool':'read-customer','arguments':{'record_id':'DEMO_FAILURE'}}),headers={'Content-Type':'application/json','Authorization':'Bearer '+bearer})
                    urllib.request.urlopen(request,timeout=15).close()
                except urllib.error.HTTPError as e:
                    assert e.code==503
                    print(json.dumps({'blocked':True}))
                else:raise AssertionError('Unavailable dependency allowed execution')
            ''')
            results[dependency + "_unavailable_blocks"] = result["blocked"]
        finally:
            docker("unpause", dependency)
            python("from pathlib import Path; Path('/tmp/verify-live-token').unlink(missing_ok=True); print('{}')")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"passed": all(results.values()), "checks": results}, indent=2), encoding="utf-8")
    print(json.dumps({"passed": all(results.values()), "checks": len(results)}))


if __name__ == "__main__":
    main()
