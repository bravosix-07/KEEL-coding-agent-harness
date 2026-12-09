import unittest
from strings import slugify
class SlugTests(unittest.TestCase):
    def test_spaces(self): self.assertEqual(slugify('  Hello  World '),'hello-world')
    def test_punctuation(self): self.assertEqual(slugify('A! B?'),'a-b')
    def test_empty(self): self.assertEqual(slugify('!!!'),'')
