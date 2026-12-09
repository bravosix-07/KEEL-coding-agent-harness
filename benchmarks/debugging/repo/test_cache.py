import unittest
from cache import Cache
class CacheTests(unittest.TestCase):
    def test_falsy(self):
        c=Cache()
        for value in (0,False,'',None):
            c.put('key',value); self.assertEqual(c.get('key','fallback'),value)
    def test_missing(self): self.assertEqual(Cache().get('missing',42),42)
