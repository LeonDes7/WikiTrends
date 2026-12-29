import type { ArticleSeries } from "./articleSeries";
import type { RangeKey } from "./series";

const lifetime = 86400000;
const limit = 20;
type Entry = { range: RangeKey; series: ArticleSeries; expires: number; aliases: string[] };
function key(name: string) {
  const title = name.replaceAll("_", " ").trim().normalize("NFC");
  const initial = title.slice(0, 1).toUpperCase();
  return initial.length === 1 ? initial + title.slice(1) : title;
}
function fresh(entries: Entry[]) {
  return entries.filter((e) => e.expires > Date.now()).slice(-limit);
}

// One small, ordered list lets an IndexedDB transaction enforce the bound across tabs.
function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("wikitrends-articles", 1);
    let abandoned = false;
    const timeout = setTimeout(() => {
      abandoned = true;
      reject(Error("Storage timeout"));
    }, 1500);
    request.onupgradeneeded = () => request.result.createObjectStore("series");
    request.onerror = request.onblocked = () => {
      clearTimeout(timeout);
      abandoned = true;
      reject(Error("Storage unavailable"));
    };
    request.onsuccess = () => {
      clearTimeout(timeout);
      if (abandoned) return request.result.close();
      request.result.onversionchange = () => request.result.close();
      resolve(request.result);
    };
  });
}
function update(db: IDBDatabase, change: (items: Entry[]) => Entry[]): Promise<Entry[]> {
  return new Promise((resolve, reject) => {
    const tx = db.transaction("series", "readwrite");
    const store = tx.objectStore("series");
    const request = store.get("fifo");
    let entries: Entry[];
    request.onsuccess = () => {
      const old: Entry[] = request.result ?? [];
      entries = change(fresh(old));
      if (old.length !== entries.length || old.some((item, i) => item !== entries[i]))
        store.put(entries, "fifo");
    };
    tx.oncomplete = () => resolve(entries);
    tx.onabort = () => reject(tx.error);
  });
}

export function articleCache() {
  let memory: Entry[] = [];
  let database: Promise<IDBDatabase> | undefined;
  let disabled = false;
  // Removes expired entries from memory and from the store.
  async function purge() {
    await access((items) => items);
  }
  // Removes every cached article, including entries that have not expired.
  async function clear(): Promise<boolean> {
    memory = [];
    if (typeof indexedDB === "undefined") return true;
    try {
      database ??= open();
      const db = await database;
      await new Promise<void>((resolve, reject) => {
        const tx = db.transaction("series", "readwrite");
        tx.objectStore("series").delete("fifo");
        tx.oncomplete = () => resolve();
        tx.onerror = tx.onabort = () => reject(tx.error ?? Error("Transaction aborted"));
      });
      return true;
    } catch {
      // Forget a failed connection so a later attempt can open the database again.
      database = undefined;
      return false;
    }
  }
  async function access(change: (entries: Entry[]) => Entry[]) {
    if (!disabled) {
      try {
        if (!("indexedDB" in globalThis)) disabled = true;
        else {
          database ??= open();
          memory = await update(await database, change);
          return memory;
        }
      } catch {
        disabled = true;
      }
    }
    memory = change(fresh(memory));
    return memory;
  }
  return {
    purge,
    clear,
    async get(requested: string, range: RangeKey, end: string, redirectFrom?: string) {
      const entries = await access((items) => {
        if (!redirectFrom) return items;
        // A second redirect may resolve to an already cached title. Keep its original expiry.
        return items.map((item) => {
          if (item.range !== range || item.series.end !== end || item.series.title !== requested)
            return item;
          return {
            ...item,
            aliases: [...new Set([...item.aliases, key(redirectFrom)])].slice(-limit),
          };
        });
      });
      const entry = entries.find(
        (e) =>
          e.range === range &&
          e.series.end === end &&
          (key(e.series.title) === key(requested) || e.aliases.includes(key(requested))),
      );
      if (!entry) return;
      return { ...entry.series, requested, redirected: key(requested) !== key(entry.series.title) };
    },
    async put(series: ArticleSeries, range: RangeKey) {
      await access((items) => {
        const other = items.filter(
          (e) =>
            e.range !== range || e.series.title !== series.title || e.series.end !== series.end,
        );
        const aliases = series.redirected ? [key(series.requested)] : [];
        const canonical = { ...series, requested: series.title, redirected: false };
        return [
          ...other,
          { series: canonical, aliases, range, expires: Date.now() + lifetime },
        ].slice(-limit);
      });
    },
  };
}
