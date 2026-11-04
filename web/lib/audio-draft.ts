const DATABASE = "hd-interview";
const STORE = "audio";

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains(STORE)) database.createObjectStore(STORE);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function finish(database: IDBDatabase, transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => {
      database.close();
      resolve();
    };
    transaction.onerror = () => {
      database.close();
      reject(transaction.error);
    };
    transaction.onabort = () => {
      database.close();
      reject(transaction.error);
    };
  });
}

export function loadAudio(): Promise<Record<string, Blob>> {
  return openDatabase().then((database) => {
    const transaction = database.transaction(STORE, "readonly");
    const store = transaction.objectStore(STORE);
    const keysRequest = store.getAllKeys();
    const valuesRequest = store.getAll();
    return finish(database, transaction).then(() => {
      const found: Record<string, Blob> = {};
      keysRequest.result.forEach((key, index) => {
        found[String(key)] = valuesRequest.result[index] as Blob;
      });
      return found;
    });
  });
}

export function saveAudio(questionId: string, blob: Blob): Promise<void> {
  return openDatabase().then((database) => {
    try {
      const transaction = database.transaction(STORE, "readwrite");
      transaction.objectStore(STORE).put(blob, questionId);
      return finish(database, transaction);
    } catch (error) {
      database.close();
      return Promise.reject(error);
    }
  });
}
