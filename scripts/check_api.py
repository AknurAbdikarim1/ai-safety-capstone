"""Provider-configured API diagnostics; retained Gemma entry point remains compatible."""
from check_gemma_api import main

if __name__ == '__main__':
    raise SystemExit(main())
