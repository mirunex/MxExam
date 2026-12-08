import os
import re
import shutil
import subprocess
import sys
import tempfile
import math
import time
from pathlib import Path

TIME_LIMIT = 5        # Python üçün saniyə
JAVA_TIME_LIMIT = 10  # Java üçün saniyə (JVM + tərtib daxil)
HARNESS = "#HARNESS\n"
LANGUAGES = ('python', 'java')


def _python_exe():
    """Həqiqi Python faylını tapır (serverdə sys.executable uwsgi ola bilər)."""
    exe = sys.executable
    if exe and os.path.basename(exe).lower().startswith('python'):
        return exe
    for base in (sys.prefix, sys.exec_prefix):
        candidate = os.path.join(base, 'bin', 'python')
        if os.path.exists(candidate):
            return candidate
    return shutil.which('python3') or shutil.which('python') or 'python3'


def _java_exe():
    import glob, os
    exe = shutil.which('java')
    if exe:
        return exe
    home = os.environ.get('JAVA_HOME')
    if home and os.path.exists(os.path.join(home, 'bin', 'java.exe')):
        return os.path.join(home, 'bin', 'java.exe')
    if home and os.path.exists(os.path.join(home, 'bin', 'java')):
        return os.path.join(home, 'bin', 'java')
    pats = [os.path.expanduser(r'~\.jdks\*\bin\java.exe'),
            r'C:\Program Files\Java\*\bin\java.exe',
            r'C:\Program Files\Eclipse Adoptium\*\bin\java.exe',
            r'C:\Program Files\Microsoft\*\bin\java.exe']
    for p in pats:
        found = sorted(glob.glob(p))
        if found:
            return found[-1]
    return 'java'


def _run_python(code, input_data):
    stdin = input_data
    if input_data.startswith(HARNESS):
        # sinif tapşırığı: gizli test kodu tələbənin koduna əlavə olunur
        code = code.rstrip("\n") + "\n\n" + input_data[len(HARNESS):]
        stdin = ""
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "solution.py"
        file.write_text(code, encoding="utf-8")
        try:
            r = subprocess.run(
                [_python_exe(), "-I", "-X", "utf8", str(file)],
                input=stdin, capture_output=True, text=True,
                encoding="utf-8", timeout=TIME_LIMIT, cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            return "", "Time limit exceeded"
    # Keep useful traceback lines and line numbers, but do not expose the
    # temporary server directory in the student's diagnostics.
    stderr = r.stderr.replace(str(file), "solution.py").strip()
    return r.stdout.strip(), stderr


def _clean_java_error(text, tmp):
    text = text.replace(str(tmp) + os.sep, '').replace(str(tmp), '')
    lines = [ln for ln in text.splitlines() if not ln.startswith('Picked up ')]
    return "\n".join(lines).strip()


def _run_java(code, input_data):
    stdin = input_data
    if input_data.startswith(HARNESS):
        stdin = input_data[len(HARNESS):]
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "Main.java"
        file.write_text(code, encoding="utf-8")
        try:
            r = subprocess.run(
                [_java_exe(), "-Xmx256m", "-Xss16m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1",
                 "-Dfile.encoding=UTF-8", str(file)],
                input=stdin, capture_output=True, text=True,
                encoding="utf-8", timeout=JAVA_TIME_LIMIT, cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            return "", "Time limit exceeded"
        except FileNotFoundError:
            return "", "Java is not installed on the server"
        # Java xəbərdarlıqları stderr-ə düşür; yalnız uğursuz çıxışı xəta say
        err = _clean_java_error(r.stderr, tmp) if r.returncode != 0 else ""
        if r.returncode != 0 and not err:
            err = f"Program exited with code {r.returncode}"
    return r.stdout.strip(), err


def run_code(code, input_data="", language="python"):
    """Kodu işə salır. (nəticə, xəta) qaytarır."""
    if language == 'java':
        return _run_java(code, input_data)
    return _run_python(code, input_data)


def run_code_timed(code, input_data="", language="python"):
    started = time.perf_counter()
    output, error = run_code(code, input_data, language)
    return output, error, time.perf_counter() - started


def _complexity_input_size(input_data):
    if input_data.startswith(HARNESS):
        # Class-task hidden cases store their generated input as a harness.
        input_data = input_data[len(HARNESS):]
    tokens = input_data.split()
    if not tokens:
        return 1
    size = max(1, len(input_data), len(tokens), len(tokens[0]))
    try:
        declared_n = int(tokens[0])
        if 0 <= declared_n <= 10_000_000:
            size = max(size, declared_n)
    except ValueError:
        pass
    return size


def complexity_timeout_message(complexity):
    return (
        f"Time limit exceeded: this task expects {complexity}. "
        f"The solution exceeded the runtime budget for that complexity; "
        f"check the algorithm and the larger hidden tests."
    )


def assess_time_complexity(task, samples, language='python'):
    """Estimate runtime growth from hidden inputs with distinct, growing n values.

    This is a benchmark heuristic, not a proof. It deliberately skips small or
    insufficient sample sets to avoid treating process startup noise as growth.
    """
    complexity = getattr(task, 'time_complexity', '')
    if not complexity:
        return ''
    functions = {
        'O(1)': lambda n: 1.0,
        'O(log n)': lambda n: math.log2(max(n, 2)),
        'O(n)': lambda n: float(n),
        'O(n log n)': lambda n: n * math.log2(max(n, 2)),
        'O(n^2)': lambda n: float(n) ** 2,
        'O(n^3)': lambda n: float(n) ** 3,
    }
    growth = functions.get(complexity)
    if growth is None:
        return ''

    by_size = {}
    for input_data, elapsed in samples:
        size = _complexity_input_size(input_data)
        if size is None:
            continue
        by_size[size] = max(by_size.get(size, 0.0), elapsed)
    points = sorted(by_size.items())
    if len(points) < 3 or points[-1][0] < points[0][0] * 8:
        return ''

    baseline = points[0][1]
    minimum_signal = 0.015 if language == 'python' else 0.08
    measured = [
        (size, elapsed - baseline)
        for size, elapsed in points
        if elapsed - baseline >= minimum_signal
    ]
    if len(measured) < 2:
        return ''

    xs = [math.log(size) for size, _ in measured]
    ys = [math.log(elapsed) for _, elapsed in measured]
    x_mean = sum(xs) / len(xs)
    y_mean = sum(ys) / len(ys)
    denominator = sum((x - x_mean) ** 2 for x in xs)
    if not denominator:
        return ''
    observed_slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / denominator
    expected_slope = (math.log(growth(points[-1][0])) - math.log(growth(points[0][0]))) / (
        math.log(points[-1][0]) - math.log(points[0][0])
    )
    return complexity_timeout_message(complexity) if observed_slope > expected_slope + 0.45 else ''


def run_python(code, input_data=""):
    """Köhnə ad (geriyə uyğunluq üçün)."""
    return run_code(code, input_data, 'python')


def check_task(task, code, language=None, enforce_complexity=False):
    """Return scored count, total, complexity error, and safe case summaries.

    Yalnız gizli testlər bal verir; görünən nümunələr heç vaxt bal qazandırmır.
    """
    tests = list(task.test_cases.filter(is_hidden=True).order_by('id'))
    language = language or getattr(task, 'language', 'python')
    passed = 0
    samples = []
    timed_out = False
    case_results = []
    for case_no, t in enumerate(tests, start=1):
        out, err, elapsed = run_code_timed(code, t.input_data, language)
        samples.append((t.input_data, elapsed))
        if err == 'Time limit exceeded':
            timed_out = True
            # A hard timeout already violates any declared bound. Avoid
            # spending the full per-test timeout on the remaining cases.
            if enforce_complexity and getattr(task, 'time_complexity', ''):
                case_results.append({
                    'case': case_no, 'passed': False,
                    'verdict': 'Time limit exceeded',
                    'reason': 'The program exceeded the time limit on this hidden test.',
                })
                break
        is_correct = not err and out == t.expected_output.strip()
        if is_correct:
            passed += 1
            case_results.append({
                'case': case_no, 'passed': True, 'verdict': 'Accepted', 'reason': '',
            })
        else:
            reason = err.strip()[:4000] if err else 'Wrong answer: the output did not match.'
            verdict = 'Time limit exceeded' if err == 'Time limit exceeded' else ('Error' if err else 'Wrong answer')
            case_results.append({
                'case': case_no, 'passed': False, 'verdict': verdict, 'reason': reason,
            })
    if timed_out and enforce_complexity and getattr(task, 'time_complexity', ''):
        for case_no in range(len(case_results) + 1, len(tests) + 1):
            case_results.append({
                'case': case_no, 'passed': False, 'verdict': 'Not run',
                'reason': 'Not run because an earlier hidden test exceeded the time limit.',
            })
    complexity_error = ''
    if enforce_complexity and getattr(task, 'time_complexity', ''):
        complexity_error = (
            complexity_timeout_message(task.time_complexity)
            if timed_out else assess_time_complexity(task, samples, language)
        )
        if complexity_error:
            passed = 0
    return passed, len(tests), complexity_error, case_results


def run_generator(code):
    """Giriş generatoru: sonunda `tests` siyahısı olan Python kodu. (siyahı, xəta) qaytarır."""
    wrapper = code.rstrip("\n") + "\n\nimport json as _j\nprint(_j.dumps([str(x) for x in tests]))\n"
    out, err = _run_python(wrapper, "")
    if err:
        return [], err
    try:
        import json
        return json.loads(out.splitlines()[-1]), ""
    except Exception:
        return [], "The generator did not return a `tests` list"
