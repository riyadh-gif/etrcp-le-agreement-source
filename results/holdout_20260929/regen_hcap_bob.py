"""Regenerate hcap_bob.py content from the f-string template in run_pipeline_mr.py
(no deploy, no ssh) and print sha256 for every registered dataset's bob_rssi."""
import ast, hashlib, sys, re
SRC = sys.argv[1]
src = open(SRC).read()
tree = ast.parse(src)
fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'deploy_run_bob_hcap')
tmpl = next(n.value for n in ast.walk(fn) if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'hcap_bob_content')
code = compile(ast.Expression(tmpl), 'tmpl', 'eval')
# resolve DATASETS via exec of the config block only
cfg = src[src.index('ALICE_BASE = '):src.index('INDOOR_PROFILE = {')]
ns = {}; exec(cfg, ns)
out = ns['BOB_BASE'] + '/files/output'
def h(inp, sf=''):
    return hashlib.sha256(eval(code, {'bob_input_file': inp, 'bob_output_dir': out, '_src_filter_val': sf}).encode()).hexdigest()
body_hash = hashlib.sha256(ast.unparse(tmpl).encode()).hexdigest()
print('template_ast_sha256', body_hash)
for k, d in ns['DATASETS'].items():
    print(h(d['bob_rssi']), k)
