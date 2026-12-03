from apiserver.contract import build_contract_app, write_contract


def main() -> None:
    path = write_contract(build_contract_app())
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
