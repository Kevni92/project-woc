"""Run the local World Service for the Compose service profile."""

import uvicorn


def main() -> None:
    uvicorn.run("service.app:app", host="0.0.0.0", port=8780, log_level="info")


if __name__ == "__main__":
    main()
