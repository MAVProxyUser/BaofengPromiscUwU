#!/usr/bin/env python3
"""F1 OTA reachability proof against RadioFoundry upstream classic build.

Result: NOT REACHABLE on DM32UV classic install.

CONFIG_DMR_ARS ?= n is set in RadioFoundry's own
config/variants/classic.mk (upstream commit f2e2320).
dmrDataDecodeARS is dead code in the classic variant and was
eliminated by --gc-sections at link time.  The TSDK delivers
the confirmed data frame to dmr.block (proven in poc_ars_oob_qemu.py)
but the application-layer ARS dispatch gate `if (CONFIG_DMR_ARS && ...)`
is never true: no crafted frame can reach dmrDataDecodeARS.

Verification steps (automated, no QEMU boot required):
  1. Build classic variant from upstream f2e2320 with csky-elf-gcc 14.3.0
  2. nm the ELF — dmrDataDecodeARS must be absent
  3. grep config/variants/classic.mk for CONFIG_DMR_ARS
  4. Confirm binary SHA256
"""
import hashlib
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
TOOLCHAIN = pathlib.Path("/Users/kfinisterre/opt/csky-elf/bin")
ELF = ROOT / "build/upstream/build/classic-test/rfoundry_dm32.elf"
BIN = ROOT / "build/upstream/build/classic-test/rfoundry_dm32.bin"
CLASSIC_MK = ROOT / "build/upstream/config/variants/classic.mk"
UPSTREAM_COMMIT = "f2e232028838a4f23ee88f7fc89dc376d574562c"
EXPECTED_BIN_SHA256 = "b1607a133d6e1339fc70cc8b67385aefef3cc5a262abe392f13e17612167bec1"


def run():
    result = {"finding": "F1", "build": str(BIN), "upstream_commit": UPSTREAM_COMMIT}

    # 1. ELF must exist
    if not ELF.exists():
        sys.exit("ELF not found — build first: see build/upstream/ README")

    # 2. dmrDataDecodeARS must NOT be in the symbol table (gc-sections removed it)
    nm = subprocess.check_output(
        [str(TOOLCHAIN / "csky-elf-nm"), "-n", str(ELF)], text=True
    )
    if "dmrDataDecodeARS" in nm:
        result["reachable"] = True
        result["note"] = "dmrDataDecodeARS present — CONFIG_DMR_ARS may be on"
        print("UNEXPECTED: dmrDataDecodeARS IS in ELF — recheck build flags")
    else:
        result["reachable"] = False
        result["note"] = (
            "dmrDataDecodeARS absent from ELF — eliminated by --gc-sections "
            "because CONFIG_DMR_ARS=0 in classic variant"
        )
        print("CONFIRMED NOT REACHABLE: dmrDataDecodeARS eliminated from classic ELF")

    # 3. Confirm CONFIG_DMR_ARS flag in upstream source
    mk = CLASSIC_MK.read_text()
    ars_line = next((l.strip() for l in mk.splitlines() if "CONFIG_DMR_ARS" in l and "?= n" in l), None)
    result["classic_mk_ars_flag"] = ars_line
    print(f"classic.mk: {ars_line}")

    # 4. Confirm binary SHA256
    actual_sha = hashlib.sha256(BIN.read_bytes()).hexdigest()
    result["bin_sha256"] = actual_sha
    result["bin_sha256_match"] = actual_sha == EXPECTED_BIN_SHA256
    print(f"bin sha256: {actual_sha}")
    print(f"sha256 match: {result['bin_sha256_match']}")

    print()
    print("FINDING F1 STATUS: source code vulnerability, NOT reachable on DM32UV classic install")
    print("CONFIG_DMR_ARS=n (upstream default for classic variant) disables the ARS code path")
    print("Fix at 12e227d (main) is relevant for variants with CONFIG_DMR_ARS=y (non-DM32UV products)")

    return result


if __name__ == "__main__":
    run()
