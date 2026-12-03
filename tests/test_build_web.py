import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import build_web  # noqa: E402


def test_build_copies_real_modules_with_manifest():
    manifest = build_web.build()
    names = {f['name'] for f in manifest['files']}
    assert {f'{m}.py' for m in build_web.MODULES} <= names
    for f in manifest['files']:
        copy = os.path.join(build_web.WEB_PY, f['name'])
        data = open(copy, 'rb').read()
        assert hashlib.sha256(data).hexdigest() == f['sha256']
        if f['name'] != 'adapter.py':  # copia exacta del módulo del repositorio
            assert data == open(os.path.join(ROOT, f['name']), 'rb').read()
    on_disk = json.load(open(os.path.join(build_web.WEB_PY, 'manifest.json')))
    assert on_disk == manifest
    build_web.build(check_only=True)


def test_web_modules_use_only_standard_library():
    for m in build_web.MODULES:
        imported = build_web.imports_of(os.path.join(ROOT, f'{m}.py'))
        assert not imported & {'numpy', 'matplotlib', 'subprocess'}


def test_forbidden_import_is_rejected(tmp_path):
    bad = tmp_path / 'malo.py'
    bad.write_text('import numpy as np\n')
    with pytest.raises(SystemExit, match='numpy'):
        build_web.check_imports('malo', str(bad), build_web.MODULES)
