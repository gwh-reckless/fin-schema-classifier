import re, json
for p in ['_test_viewer.html', '_test_viewer_expand.html']:
    h = open(p, 'r', encoding='utf-8').read()
    m = re.search(r'<script id="level-data"[^>]*>(.*?)</script>', h, re.S)
    d = json.loads(m.group(1))
    total = sum(len(g['数据项']) for g in d['data'])
    print(f'{p}: items={total}, size={len(h)}')
    # sanity checks for the new UI bits
    for token in ['btn-export-json', 'field-name', 'field-desc', 'field-level',
                  'field-expand', 'btn-del', 'beforeunload', 'exportJSON']:
        assert token in h, f'{p} missing {token}'
    print('  all edit-ui tokens present')
