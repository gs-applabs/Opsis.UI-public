# R108 — CPU profile verifier test evidence and host warning remediation

2026-12-04. The exact R107 verifier and unittest source were reconstructed locally from the GitHub file contents; Git blob hashes checked before execution:
- verify_cpu_profile.py: 6ede0ecfeff553b3a3c1c713676a9b7cb2fd0585
- test_r107_cpu_profile.py: 59756751dc06dfb03cf86886168068564ededaa3

Local Python 3.13.5, command `python -m unittest -v test_r107_cpu_profile`: 6 tests, all PASS, elapsed 0.003s. Tests use synthetic version lookups and simulated interpreter versions. This verifies verifier logic only, not Windows PowerShell or a new Python 3.15 runtime. Actual Python 3.15.2 evidence remains R106.

Host branch commit 06f2ee84f21d04dc18c2aa1b180b5895f2088ab1 addresses five warning sites; build CI 47334049566 pending at observation. Two Authenticode warnings retained pending safe API migration; no claim of zero warnings. UI release branch e8a3322a48e100fd0427d4a7813340c3d4156689, CI 47333342710 queued at observation. AssemblyVersion stays 0.1.0.0, FileVersion 0.6.1.0. No production deployment or branch merge. Fixed Cinematic Engine milestone count stays 55/75; no new native GPU or inference evidence.
