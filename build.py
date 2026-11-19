"""
Build script for Jungle (Dou Shou Qi) board game.
Creates a standalone Windows executable using PyInstaller.
"""

import sys
import shutil
import subprocess
from pathlib import Path

# Project directories
PROJECT_DIR = Path(__file__).parent.absolute()
SRC_DIR = PROJECT_DIR / "src"
RELEASE_DIR = PROJECT_DIR / "release"
DIST_DIR = PROJECT_DIR / "dist"
BUILD_DIR = PROJECT_DIR / "build"


def clean_build_artifacts():
    """Remove previous build artifacts."""
    print("Cleaning build artifacts...")

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
        print(f"  Removed {DIST_DIR}")

    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
        print(f"  Removed {BUILD_DIR}")

    spec_file = PROJECT_DIR / "seekr_jungle.spec"
    if spec_file.exists():
        spec_file.unlink()
        print(f"  Removed {spec_file}")


RELEASE_README_BACKUP = PROJECT_DIR / "build" / "release_README.md"


def ensure_release_dir():
    """Ensure release directory exists and is clean.

    The release-specific README.md is tracked in git; snapshot it before the
    wipe so it can be restored afterwards.
    """
    readme = RELEASE_DIR / "README.md"
    if readme.exists():
        BUILD_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(readme, RELEASE_README_BACKUP)

    if RELEASE_DIR.exists():
        for item in RELEASE_DIR.iterdir():
            if item.is_file():
                item.unlink()
            elif item.is_dir():
                shutil.rmtree(item)
    else:
        RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Release directory ready: {RELEASE_DIR}")


def copy_additional_files():
    """Copy additional files to release directory."""
    # Ship a self-contained end-user README (release-specific variant),
    # falling back to the repo README if it is missing.
    readme_dst = RELEASE_DIR / "README.md"
    if RELEASE_README_BACKUP.exists():
        shutil.copy2(RELEASE_README_BACKUP, readme_dst)
        print("  Restored release/README.md")
    elif (PROJECT_DIR / "README.md").exists():
        shutil.copy2(PROJECT_DIR / "README.md", readme_dst)
        print("  Copied README.md to release")

    # Copy prompt.md
    prompt_src = PROJECT_DIR / "prompt.md"
    prompt_dst = RELEASE_DIR / "prompt.md"
    if prompt_src.exists():
        shutil.copy2(prompt_src, prompt_dst)
        print(f"  Copied prompt.md to release")


def build_executable():
    """Build the executable using PyInstaller."""
    print("Building executable with PyInstaller...")

    # PyInstaller command. The package root (repo root) goes on pathex so
    # absolute `src.*` imports resolve; no source files are shipped as data.
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "seekr_jungle",
        "--onefile",  # Single-file exe (onedir crashes with COM/RPC_E_CHANGE_MODE)
        "--windowed",  # No console window
        "--paths", str(PROJECT_DIR),  # Repo root on sys.path for src.* imports
        "--clean",  # Clean build
        "--noconfirm",  # Overwrite without asking
        "--distpath", str(RELEASE_DIR),  # Output to release folder
        "--workpath", str(BUILD_DIR),  # Build directory
        "--specpath", str(PROJECT_DIR),  # Spec file location
        str(SRC_DIR / "main.py"),  # Entry point
    ]

    print(f"Running: {' '.join(cmd)}")

    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print("Build completed successfully!")
        if result.stdout:
            print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Build failed with error code {e.returncode}")
        if e.stdout:
            print("STDOUT:", e.stdout)
        if e.stderr:
            print("STDERR:", e.stderr)
        return False
    except FileNotFoundError:
        print("PyInstaller not found. Please install it: pip install pyinstaller")
        return False


def verify_build():
    """Verify the build was successful."""
    # onefile build places the exe directly in RELEASE_DIR
    exe_path = RELEASE_DIR / "seekr_jungle.exe"

    if exe_path.exists():
        file_size = exe_path.stat().st_size
        print(f"\n[OK] Build verified: {exe_path}")
        print(f"  File size: {file_size / 1024 / 1024:.2f} MB")
        return True
    else:
        print(f"\n[FAIL] Build verification failed: {exe_path} not found")
        return False


def print_release_contents():
    """Print the contents of the release directory."""
    print("\nRelease directory contents:")
    for item in RELEASE_DIR.rglob("*"):
        if item.is_file():
            rel_path = item.relative_to(RELEASE_DIR)
            size = item.stat().st_size
            print(f"  {rel_path} ({size / 1024:.1f} KB)")


def main():
    """Main build function."""
    print("=" * 60)
    print("Jungle (Dou Shou Qi) - Build Script")
    print("=" * 60)

    # Step 1: Clean previous build
    clean_build_artifacts()

    # Step 2: Ensure release directory
    ensure_release_dir()

    # Step 3: Build executable
    success = build_executable()

    if not success:
        print("\nBuild failed!")
        sys.exit(1)

    # Step 4: Copy additional files
    copy_additional_files()

    # Step 5: Verify build
    if not verify_build():
        sys.exit(1)

    # Step 6: Print release contents
    print_release_contents()

    print("\n" + "=" * 60)
    print("Build completed successfully!")
    print(f"Release folder: {RELEASE_DIR}")
    print("To run the application:")
    print(f"  cd {RELEASE_DIR}")
    print("  seekr_jungle.exe")
    print("=" * 60)




if __name__ == "__main__":
    main()
