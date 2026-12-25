import subprocess, sys
cases = [
    'tests/test_api.py::test_database_health_executes_query',
    'tests/test_api.py::test_eval_token_returns_unique_bearer_token',
    'tests/test_api.py::test_eval_token_rejects_unsupported_diet',
]
for case in cases:
    print(f'=== {case} ===', flush=True)
    try:
        result = subprocess.run([sys.executable, '-m', 'pytest', '-vv', '-s', case], timeout=15)
        print(f'EXIT {result.returncode}', flush=True)
        if result.returncode:
            sys.exit(result.returncode)
    except subprocess.TimeoutExpired:
        print('TIMEOUT after 15 seconds', flush=True)
        sys.exit(124)
