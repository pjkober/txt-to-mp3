#!/usr/bin/env python3
"""Custom test runner for sandboxed execution without homebrew library issues."""

import sys
import inspect
import importlib.util
import contextlib
import types
import unittest
import tempfile
import traceback
import itertools
from pathlib import Path

# --- Pytest Shim Implementation ---
mock_pytest = types.ModuleType("pytest")


class ExceptionInfo:
    def __init__(self):
        self.value = None


@contextlib.contextmanager
def raises_cm(expected_exception):
    info = ExceptionInfo()
    try:
        yield info
    except expected_exception as e:
        info.value = e
    else:
        raise AssertionError(f"Expected exception {expected_exception} but none was raised")


mock_pytest.raises = raises_cm


def fixture_decorator(func):
    func._is_fixture = True
    return func


mock_pytest.fixture = fixture_decorator


def fail(msg=""):
    raise AssertionError(msg)


mock_pytest.fail = fail


def skip(msg=""):
    raise unittest.SkipTest(msg)


mock_pytest.skip = skip


class Mark:
    def parametrize(self, argnames, argvalues):
        def decorator(func):
            if not hasattr(func, "_parametrize"):
                func._parametrize = []
            # We insert at the beginning because decorators are evaluated bottom-up
            func._parametrize.insert(0, (argnames, argvalues))
            return func

        return decorator


mock_pytest.mark = Mark()

# Register the shim
sys.modules["pytest"] = mock_pytest


# --- Built-in Fixtures ---
class MonkeyPatch:
    def __init__(self):
        self._setattrs = []

    def setattr(self, *args, **kwargs):
        if len(args) == 2:
            target, value = args
            parts = target.split(".")
            module_path = ".".join(parts[:-1])
            name = parts[-1]
            import importlib

            obj = importlib.import_module(module_path)
        elif len(args) == 3:
            obj, name, value = args
        else:
            raise TypeError("setattr() takes 2 or 3 positional arguments")

        orig = getattr(obj, name, None)
        has_orig = hasattr(obj, name)
        self._setattrs.append((obj, name, has_orig, orig))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, has_orig, orig in reversed(self._setattrs):
            if has_orig:
                setattr(obj, name, orig)
            else:
                try:
                    delattr(obj, name)
                except AttributeError:
                    pass


# --- Test Runner Core ---
def get_parametrize_combinations(func):
    if not hasattr(func, "_parametrize"):
        return [{}]

    dec_params = []
    for argnames_str, argvalues in func._parametrize:
        names = [n.strip() for n in argnames_str.split(",") if n.strip()]
        dicts = []
        for val in argvalues:
            if len(names) == 1:
                dicts.append({names[0]: val})
            else:
                dicts.append(dict(zip(names, val)))
        dec_params.append(dicts)

    combinations = []
    for prod in itertools.product(*dec_params):
        merged = {}
        for d in prod:
            merged.update(d)
        combinations.append(merged)
    return combinations


def run_test_file(file_path: Path):
    module_name = file_path.stem
    spec = importlib.util.spec_from_file_location(module_name, str(file_path))
    if not spec or not spec.loader:
        return [], []

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    # Gather fixtures in the module
    fixtures = {}
    for name, obj in inspect.getmembers(module):
        if inspect.isfunction(obj) and getattr(obj, "_is_fixture", False):
            fixtures[name] = obj

    passed = []
    failed = []

    # Check for unittest.TestCase classes
    test_cases = []
    for name, obj in inspect.getmembers(module):
        if inspect.isclass(obj) and issubclass(obj, unittest.TestCase):
            test_cases.append(obj)

    if test_cases:
        print(f"Running unittest cases in {module_name}...")
        suite = unittest.TestSuite()
        for tc in test_cases:
            suite.addTest(unittest.makeSuite(tc))
        runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=1)
        result = runner.run(suite)
        for test, error in result.failures + result.errors:
            failed.append((f"{module_name}.{test}", error))
        # Account for passed unittest tests
        passed_count = result.testsRun - len(result.failures) - len(result.errors)
        for _ in range(passed_count):
            passed.append(f"{module_name}.unittest_case")

    # Find standalone test functions
    test_funcs = []
    for name, obj in inspect.getmembers(module):
        if name.startswith("test_") and inspect.isfunction(obj):
            test_funcs.append((name, obj))

    for name, func in test_funcs:
        combinations = get_parametrize_combinations(func)
        sig = inspect.signature(func)

        for combo in combinations:
            combo_desc = ", ".join(f"{k}={v}" for k, v in combo.items())
            test_name = f"{module_name}.{name}" + (f"[{combo_desc}]" if combo_desc else "")

            # Setup fixtures and run
            cleanups = []
            resolved_args = {}
            try:
                for param_name in sig.parameters:
                    if param_name in combo:
                        resolved_args[param_name] = combo[param_name]
                    elif param_name == "monkeypatch":
                        mp = MonkeyPatch()
                        resolved_args[param_name] = mp
                        cleanups.append(mp.undo)
                    elif param_name == "tmp_path":
                        td = tempfile.TemporaryDirectory()
                        resolved_args[param_name] = Path(td.name)
                        cleanups.append(td.cleanup)
                    elif param_name in fixtures:
                        fix_func = fixtures[param_name]
                        if inspect.isgeneratorfunction(fix_func):
                            gen = fix_func()
                            # If the generator takes arguments, resolve them too
                            # (not needed for simple fixtures in this project)
                            val = next(gen)
                            resolved_args[param_name] = val

                            def make_cleanup(g):
                                def c():
                                    try:
                                        next(g)
                                    except StopIteration:
                                        pass

                                return c

                            cleanups.append(make_cleanup(gen))
                        else:
                            resolved_args[param_name] = fix_func()
                    else:
                        raise ValueError(f"Fixture or parameter '{param_name}' not resolved")

                # Execute test function
                func(**resolved_args)
                passed.append(test_name)
                print(f"  PASSED: {test_name}")
            except Exception:
                tb = traceback.format_exc()
                failed.append((test_name, tb))
                print(f"  FAILED: {test_name}\n{tb}")
            finally:
                # Run cleanups in reverse order
                for cleanup in reversed(cleanups):
                    try:
                        cleanup()
                    except Exception:
                        pass

    return passed, failed


def main():
    repo_root = Path(__file__).resolve().parent
    sys.path.insert(0, str(repo_root))
    test_dir = repo_root / "test"

    args = sys.argv[1:]
    if args:
        test_files = []
        for arg in args:
            p = Path(arg)
            if p.exists():
                test_files.append(p)
            else:
                p_test = test_dir / arg
                if p_test.exists():
                    test_files.append(p_test)
                elif (test_dir / f"test_{arg}").exists():
                    test_files.append(test_dir / f"test_{arg}")
                elif (test_dir / f"{arg}.py").exists():
                    test_files.append(test_dir / f"{arg}.py")
                elif (test_dir / f"test_{arg}.py").exists():
                    test_files.append(test_dir / f"test_{arg}.py")
                else:
                    print(f"Warning: Test file or path not found: {arg}")
    else:
        test_files = sorted(test_dir.glob("test_*.py"))

    total_passed = []
    total_failed = []

    for f in test_files:
        print(f"\nAnalyzing test file: {f.name}")
        p, fail_list = run_test_file(f)
        total_passed.extend(p)
        total_failed.extend(fail_list)

    print("\n" + "=" * 50)
    print("TEST SUMMARY")
    print(f"Passed: {len(total_passed)}")
    print(f"Failed: {len(total_failed)}")
    print("=" * 50)

    if total_failed:
        print("\nFailed tests details:")
        for name, tb in total_failed:
            print(f"\n--- {name} ---")
            print(tb)
        sys.exit(1)
    else:
        print("\nAll tests passed successfully!")
        sys.exit(0)


if __name__ == "__main__":
    main()
