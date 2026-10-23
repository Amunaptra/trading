"""No network or financial mutation: actual singleton namespace and tool ordering."""
import ast
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import successor_writer_namespace as guard


class WriterNamespaceTests(unittest.TestCase):
    def case(self, *, lines=None, raw=None, links=None):
        command = ['python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2',
                   '--root', str(guard.ROOT)]
        with patch.object(Path, 'stat', return_value=SimpleNamespace(st_dev=1, st_ino=90)), \
                patch.object(Path, 'read_text', return_value=lines or '5: FLOCK ADVISORY WRITE 100 00:6a:90 0 EOF'), \
                patch.object(Path, 'open', return_value=BytesIO(raw if raw is not None else '\0'.join(command).encode()+b'\0')), \
                patch.object(guard.os, 'major', return_value=0, create=True), \
                patch.object(guard.os, 'minor', return_value=106, create=True), \
                patch.object(guard.os, 'readlink', side_effect=links or ['mnt:[10]', 'mnt:[10]']):
            return guard.require_manager_namespace()

    def test_actual_writer_accepted(self):
        self.assertEqual(self.case(), 100)

    def test_other_namespace_rejected(self):
        with self.assertRaisesRegex(ValueError, 'actual_v4_manager_namespace'):
            self.case(links=['mnt:[10]', 'mnt:[11]'])

    def test_transient_contender_does_not_change_owner(self):
        self.assertEqual(self.case(lines='5: FLOCK ADVISORY WRITE 100 00:6a:90 0 EOF\n6: -> FLOCK ADVISORY WRITE 101 00:6a:90 0 EOF'), 100)

    def test_other_device_inode_and_nonwrite_locks_rejected(self):
        for text in ('5: FLOCK ADVISORY WRITE 100 00:6b:90 0 EOF',
                     '5: FLOCK ADVISORY WRITE 100 00:6a:91 0 EOF',
                     '5: FLOCK ADVISORY READ 100 00:6a:90 0 EOF',
                     '5: POSIX ADVISORY WRITE 100 00:6a:90 0 EOF'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.case(lines=text)

    def test_duplicate_or_invalid_owner_rejected(self):
        for text in ('bad', '5: FLOCK ADVISORY WRITE -1 00:6a:90 0 EOF',
                     '5: FLOCK ADVISORY WRITE bad 00:6a:90 0 EOF',
                     '5: FLOCK ADVISORY WRITE 100 00:6a:90 0 EOF\n6: FLOCK ADVISORY WRITE 101 00:6a:90 0 EOF'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.case(lines=text)

    def test_wrong_or_unbounded_command_rejected(self):
        for raw in (b'python\0helper.py\0', b'x'*4097, b'\xff'):
            with self.subTest(raw_length=len(raw)), self.assertRaises(ValueError):
                self.case(raw=raw)

    def test_missing_proc_fails_without_writes(self):
        with patch.object(Path, 'stat', side_effect=FileNotFoundError), self.assertRaises(ValueError):
            guard.require_manager_namespace()

    def test_three_tools_check_namespace_before_financial_imports(self):
        root = Path(__file__).resolve().parent
        for name in ('test_successor_parallel_demo.py', 'test_successor_frozen_limit_demo.py',
                     'test_successor_tp_limit_capability.py'):
            tree = ast.parse((root/name).read_text(encoding='utf-8'))
            main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
            check = next(n.lineno for n in ast.walk(main) if isinstance(n, ast.Call)
                         and isinstance(n.func, ast.Name) and n.func.id == 'require_manager_namespace')
            locks = [n.lineno for n in ast.walk(main) if isinstance(n, ast.Call)
                     and isinstance(n.func, ast.Name) and n.func.id == 'maintenance_lock']
            self.assertTrue(locks and check < min(locks), name)
            imports = [n.lineno for n in ast.walk(main) if isinstance(n, ast.ImportFrom)
                       and n.module == 'tools.repair_successor_velvet_incident']
            self.assertTrue(imports and check < min(imports), name)

    def legacy_mains(self):
        root=Path(__file__).resolve().parent
        for name in ('test_successor_br_protection_demo.py','test_successor_demo_roundtrip_v2.py',
                     'test_successor_full_universe_demo.py','test_successor_full_ui_demo.py'):
            tree=ast.parse((root/name).read_text(encoding='utf-8'))
            yield name,next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')

    def test_legacy_entrypoints_check_before_any_main_body_action(self):
        for name,main in self.legacy_mains():
            first,second=main.body[:2]
            self.assertIsInstance(first,ast.ImportFrom,name)
            self.assertEqual(first.module,'tools.successor_writer_namespace',name)
            self.assertIsInstance(second,ast.Expr,name)
            self.assertEqual(second.value.func.id,'require_manager_namespace',name)

    def test_legacy_wrong_namespace_rejects_before_constructor_parser_or_mutation(self):
        for name,main in self.legacy_mains():
            # Execute the actual main AST without top-level financial imports.
            # No body globals are supplied: reaching any later action fails.
            namespace={}
            exec(compile(ast.Module(body=[main],type_ignores=[]),name,'exec'),namespace)
            with self.subTest(name=name), patch.object(guard,'require_manager_namespace',
                    side_effect=ValueError('wrong_manager_namespace')) as check:
                with self.assertRaisesRegex(ValueError,'wrong_manager_namespace'):
                    namespace['main']()
                check.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
