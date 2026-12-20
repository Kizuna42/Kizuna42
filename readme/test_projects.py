"""Offline checks for PROJECTS.md and the bilingual profile."""
import unittest
from unittest.mock import mock_open, patch

from build import Stop, USER, project_count


def row(name):
    return f'- **[{name}](https://github.com/{USER}/{name})**\n'


def count(index):
    with patch('builtins.open', mock_open(read_data=index)):
        return project_count()


class ProjectIndexTest(unittest.TestCase):
    def test_only_project_rows_count(self):
        header = f'## Projects\n[Profile](https://github.com/{USER})\n\n'
        self.assertEqual(count(header + row('first') + '  Description\n' + row('two-2')), 2)

    def test_malformed_items_do_not_silently_lower_the_count(self):
        for item in ['* **[', '+ **[', '  - **[', '- [', '1. **[', '1) **[', '-  **[']:
            with self.subTest(item=item), self.assertRaisesRegex(Stop, r'PROJECTS\.md:2\b'):
                count(row('first') + row('second').replace('- **[', item))

    def test_empty_duplicate_and_foreign_indexes_stop(self):
        foreign = row('second').replace(f'/{USER}/', '/another-owner/')
        for index in ['', row('app') + row('APP'), row('app') + foreign]:
            with self.subTest(index=index), self.assertRaises(Stop):
                count(index)


if __name__ == '__main__':
    unittest.main()
