#!/usr/bin/env python3
"""Memtable — in-memory sorted buffer for LSM-tree databases.

One file. Zero deps. Does one thing well.

Red-black tree backed sorted map with size tracking and flush-to-SSTable.
The write path of LevelDB/RocksDB: writes go to memtable, flush when full.
"""
import sys, time

RED, BLACK = True, False

class RBNode:
    __slots__ = ('key', 'val', 'color', 'left', 'right', 'size_bytes')
    def __init__(self, key, val, color=RED):
        self.key = key
        self.val = val
        self.color = color
        self.left = self.right = None
        self.size_bytes = len(key.encode()) + len(val.encode()) if isinstance(val, str) else len(key.encode()) + 8

class Memtable:
    def __init__(self, max_bytes=4 * 1024 * 1024):
        self.root = None
        self.count = 0
        self.bytes_used = 0
        self.max_bytes = max_bytes
        self.seq = 0

    def put(self, key, value):
        self.seq += 1
        node_bytes = len(key.encode()) + (len(value.encode()) if isinstance(value, str) else 8)
        self.root = self._insert(self.root, key, value)
        self.bytes_used += node_bytes

    def get(self, key):
        node = self.root
        while node:
            if key < node.key: node = node.left
            elif key > node.key: node = node.right
            else:
                return None if node.val == '__TOMBSTONE__' else node.val
        return None

    def delete(self, key):
        self.put(key, '__TOMBSTONE__')

    def should_flush(self):
        return self.bytes_used >= self.max_bytes

    def scan(self, start=None, end=None):
        results = []
        self._inorder(self.root, results, start, end)
        return results

    def flush(self):
        """Return sorted entries and reset."""
        entries = self.scan()
        self.root = None
        self.count = 0
        self.bytes_used = 0
        return entries

    def _inorder(self, node, results, start, end):
        if not node: return
        if start is None or node.key >= start:
            self._inorder(node.left, results, start, end)
        if (start is None or node.key >= start) and (end is None or node.key <= end):
            results.append((node.key, node.val))
        if end is None or node.key <= end:
            self._inorder(node.right, results, start, end)

    def _is_red(self, n):
        return n is not None and n.color == RED

    def _rotate_left(self, h):
        x = h.right
        h.right = x.left
        x.left = h
        x.color = h.color
        h.color = RED
        return x

    def _rotate_right(self, h):
        x = h.left
        h.left = x.right
        x.right = h
        x.color = h.color
        h.color = RED
        return x

    def _flip(self, h):
        h.color = RED
        h.left.color = BLACK
        h.right.color = BLACK

    def _insert(self, h, key, val):
        if h is None:
            self.count += 1
            return RBNode(key, val, RED)
        if key < h.key: h.left = self._insert(h.left, key, val)
        elif key > h.key: h.right = self._insert(h.right, key, val)
        else: h.val = val  # update
        if self._is_red(h.right) and not self._is_red(h.left): h = self._rotate_left(h)
        if self._is_red(h.left) and self._is_red(h.left.left if h.left else None): h = self._rotate_right(h)
        if self._is_red(h.left) and self._is_red(h.right): self._flip(h)
        return h

    def __len__(self):
        return self.count

def main():
    mt = Memtable(max_bytes=1024)
    for i in range(100):
        mt.put(f"key-{i:05d}", f"value-{i}")
        if mt.should_flush():
            entries = mt.flush()
            print(f"Flushed {len(entries)} entries to SSTable")
    # Final state
    print(f"\nMemtable: {len(mt)} keys, {mt.bytes_used} bytes / {mt.max_bytes} max")
    mt.delete("key-00050")
    print(f"get('key-00050') after delete: {mt.get('key-00050')}")
    print(f"get('key-00060'): {mt.get('key-00060')}")
    scan = mt.scan("key-00055", "key-00065")
    print(f"scan[55..65]: {[(k,v) for k,v in scan if v != '__TOMBSTONE__']}")

if __name__ == "__main__":
    main()
