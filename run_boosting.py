"""Run the four trusted lab notebooks in separate local IPython processes."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FILES = {17: "17_xgboost.ipynb", 18: "18_lightgbm.ipynb",
         19: "19_catboost.ipynb", 20: "20_model_comparison.ipynb"}


def execute(number, *, files=None):
    import nbformat
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.utils.capture import capture_output
    from boost_suite import REPORT

    source = ROOT / "notebooks" / (FILES if files is None else files)[number]
    out = ROOT / REPORT.parent / "executed"
    out.mkdir(parents=True, exist_ok=True)
    nb = nbformat.read(source, as_version=4)
    shell = InteractiveShell.instance()
    for position, cell in enumerate(nb.cells, 1):
        if cell.cell_type != "code":
            continue
        print(f"  Cell {position}/{len(nb.cells)}", flush=True)
        with capture_output() as output:
            result = shell.run_cell(cell.source, store_history=True)
        result.raise_error()
        cell.execution_count = result.execution_count
        cell.outputs = []
        for stream in ("stdout", "stderr"):
            text = getattr(output, stream)
            if text:
                cell.outputs.append(nbformat.v4.new_output("stream", name=stream, text=text))
                print(text, end="", flush=True)
        for display in output.outputs:
            cell.outputs.append(nbformat.v4.new_output("display_data", data=display.data,
                                                      metadata=display.metadata))
    nbformat.validate(nb)
    nbformat.write(nb, out / source.name)
    print("Completed", out / source.name, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, choices=FILES, default=17)
    parser.add_argument("--execute", type=int, choices=FILES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute:
        execute(args.execute)
        return
    from boost_suite import LIBRARIES, backend, REPORT
    import experiments as lab
    for i, family in enumerate(LIBRARIES, 17):
        if i >= args.start:
            backend(family)
    lab.development(ROOT)
    for number in range(args.start, 21):
        print("Running", FILES[number], flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--execute", str(number)],
                       cwd=ROOT, check=True)
    print("Comparison ready", ROOT / REPORT)


if __name__ == "__main__":
    main()
