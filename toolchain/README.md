# sqlrun

Some tests run SQL on SQLite **3.12.2**, the version inside the player, because it lacks
features newer SQLite versions have. `sqlrun.c` is a tiny driver for that version:

```sh
cd toolchain
curl -LO https://www.sqlite.org/2016/sqlite-amalgamation-3120200.zip
unzip sqlite-amalgamation-3120200.zip
cc -O2 -o sqlrun sqlrun.c sqlite-amalgamation-3120200/sqlite3.c -lpthread -ldl -lm
```

The tests look for `toolchain/sqlrun` (or the path in the `SQLRUN` environment variable).
