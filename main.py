"""One launcher for running from source:
     python main.py            -> controller (main PC)
     python main.py observer   -> observer overlay (observer PC)
"""
import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].lower().startswith("obs"):
        from observer_client import main
        sys.exit(main())
    from control_panel import main
    main()
