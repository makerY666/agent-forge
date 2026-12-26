"""每个任务独占一个 SQLite 文件。进程退出后，下一次打开还能查原件和操作状态。"""
import hashlib
import json
import sqlite3


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode("utf-8")).hexdigest()


class Journal:
    """单个写者，单次 put 为一个事务。它不会把外部操作也放进本地事务。"""

    def __init__(self, path, task):
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
            self.db.execute("INSERT OR IGNORE INTO notes VALUES ('@task', ?)", (encode(task),))
        if encode(self.get("@task")) != encode(task):
            self.close()
            raise ValueError("检查点属于其他任务或另一版配置。")

    def get(self, key, default=None):
        row = self.db.execute("SELECT body FROM notes WHERE id = ?", (key,)).fetchone()
        return default if row is None else json.loads(row[0])

    def put(self, key, value):
        if key.startswith("@"):
            raise ValueError("原始记录不可替换。")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO notes VALUES (?, ?)", (key, encode(value)))

    def save(self, receipt):
        """只追加，重复保存同一凭证可以接受，同号异文需要调查。"""
        key = "@" + receipt["ref"]
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO notes VALUES (?, ?)", (key, encode(receipt)))
            if encode(self.get(key)) != encode(receipt):
                raise ValueError("原件编号冲突：" + key)
        return {"ref": receipt["ref"], "digest": digest(receipt)}

    def original(self, link):
        row = self.get("@" + link["ref"])
        if row is None or digest(row) != link["digest"]:
            raise ValueError("原件缺失或内容已改变：" + link["ref"])
        return row

    def close(self):
        self.db.close()


def remember(book, key, load):
    """先查本地的只读快照。只限同一任务中的不可变观察，不能缓存动态授权或设备状态。"""
    link = book.get(key)
    if link is None:
        link = book.save(load())
        book.put(key, link)
    return book.original(link)


def fold(book, summary):
    """交接时只带原件索引。每次都回查原件，不给上一份摘要再做摘要。"""
    links = summary["links"]
    kinds = {}
    for link in links:
        item = book.original(link)
        kind = item["kind"]
        kinds[kind] = kinds.get(kind, 0) + 1
    return {"links": links, "counts": kinds, "folds": summary["folds"] + 1}
