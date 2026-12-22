Frozen golden fixtures (never edit; hashes in ../fixtures.sha256).

sample.txt            byte-for-byte copy of root sample.txt.
baseline.dat          byte-for-byte copy of root baseline.dat ("sample.txt|D9E3\r\n").
baseline_mismatch.dat derived from fixtures/baseline.dat: same bytes except the
                      last hash digit changed 3 -> 4 ("sample.txt|D9E4\r\n"). Used for
                      the ALERT scenario. Produced with a one-off python3 -B script
                      reading only the fixture copy; the emulator was not run.
