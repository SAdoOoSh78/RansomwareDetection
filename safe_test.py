from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    test_folder = Path("C:\\Users\\fadya\\OneDrive\\Desktop\\RansomwareTest")

    if test_folder.is_symlink():
        print("Unsafe test folder")
        return

    test_folder.mkdir(exist_ok=True)

    print("Starting safe file activity test")

    with TemporaryDirectory(dir=test_folder) as run_folder:
        folder = Path(run_folder)

        for i in range(20):
            file = folder / f"test_{i}.txt"
            file.write_text("Test data", encoding="utf-8")
            print(f"Created: {file.name}")

        for i in range(20):
            file = folder / f"test_{i}.txt"
            file.write_text("Updated test data", encoding="utf-8")
            print(f"Modified: {file.name}")

        for i in range(20):
            file = folder / f"test_{i}.txt"
            new_file = folder / f"renamed_{i}.txt"
            file.rename(new_file)
            print(f"Renamed: {new_file.name}")

        for i in range(20):
            file = folder / f"renamed_{i}.txt"
            file.unlink()
            print(f"Deleted: {file.name}")

    print("Safe test completed")


if __name__ == "__main__":
    main()