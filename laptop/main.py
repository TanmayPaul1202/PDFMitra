import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if "--check" in sys.argv:
        from offlinepdf.check import run
        sys.exit(run(sys.argv[sys.argv.index("--check") + 1]))
    from offlinepdf.gui import main
    sys.exit(main())
