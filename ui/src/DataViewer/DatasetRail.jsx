import { useEffect, useMemo, useRef, useState } from 'react';

import { dataApi } from './api';
import styles from './DataViewer.module.css';
import { useAsync } from './state';

// File times are UTC epoch seconds, shown in the browser's time zone.
function dayKey(date) {
  return date.toDateString();
}

function ago(mtime) {
  const date = new Date(mtime * 1000);
  const s = Date.now() / 1000 - mtime;
  if (s < 90) {
    return 'just now';
  }
  if (s < 3600) {
    return `${Math.round(s / 60)} min ago`;
  }
  const time = date.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });
  if (dayKey(date) === dayKey(new Date())) {
    return time;
  }
  const day = date.toLocaleDateString([], {
    day: '2-digit',
    month: '2-digit',
  });
  return `${day} ${time}`;
}

/** Browse folders; the datasets of the open one, grouped by folder, newest first. */
export default function DatasetRail(props) {
  const { root, path, livePath, refresh } = props;
  const { deep, setDeep, onBrowse, onOpen } = props;
  const [reload, setReload] = useState(0);
  const list = useAsync(
    () => dataApi.browse(root, deep),
    [root, deep, refresh, reload],
  );
  const { directory, parent, folders = [], datasets } = list.data || {};

  const [typed, setTyped] = useState(root);
  const input = useRef(null);
  useEffect(() => {
    const folder = directory || root;
    setTyped(folder);
    input.current.value = folder;
    input.current.scrollLeft = input.current.scrollWidth; // its end tells most
  }, [directory, root]);

  const groups = useMemo(() => {
    const out = new Map();
    (datasets || []).forEach((d) => {
      out.set(d.dir, [...(out.get(d.dir) || []), d]);
    });
    return [...out.entries()];
  }, [datasets]);

  return (
    <nav className={styles.rail} aria-label="Datasets">
      <div className={styles.railHead}>
        <span>Datasets</span>
        {datasets && <span className={styles.count}>{datasets.length}</span>}
      </div>
      <form
        className={styles.railPath}
        onSubmit={(e) => {
          e.preventDefault();
          onBrowse(typed.trim());
        }}
      >
        <button
          type="button"
          className={styles.iconBtn}
          title="Up one folder"
          disabled={!parent}
          onClick={() => onBrowse(parent)}
        >
          ↑
        </button>
        <input
          ref={input}
          value={typed}
          title={typed}
          aria-label="Folder"
          spellCheck={false}
          onChange={(e) => setTyped(e.target.value)}
        />
        <button
          type="button"
          className={styles.iconBtn}
          title="Read the folder again"
          onClick={() => setReload((n) => n + 1)}
        >
          ↻
        </button>
      </form>
      <label className={styles.railDeep}>
        <input
          type="checkbox"
          checked={deep}
          onChange={(e) => setDeep(e.target.checked)}
        />
        Include subfolders
      </label>
      {list.loading && !list.data && (
        <div className={styles.skeletonList}>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className={styles.skeleton} />
          ))}
        </div>
      )}
      {list.error && (
        <p className={`${styles.railNote} ${styles.error}`}>
          {list.error.message}
        </p>
      )}
      {folders.map((f) => (
        <button
          key={f}
          type="button"
          className={styles.railFolder}
          title={f}
          onClick={() => onBrowse(`${directory === '/' ? '' : directory}/${f}`)}
        >
          ▸ {f}
        </button>
      ))}
      {datasets && datasets.length === 0 && (
        <p className={styles.railNote}>No datasets in this folder.</p>
      )}
      {groups.map(([dir, items]) => (
        <section key={dir} className={styles.railGroup}>
          <h4 title={dir}>{dir.split('/').pop() || dir}</h4>
          {items.map((d) => (
            <button
              key={d.path}
              type="button"
              className={`${styles.railItem} ${
                d.path === path ? styles.on : ''
              }`}
              onClick={() => onOpen(d.path, directory)}
            >
              <span className={styles.railName}>{d.name}</span>
              <span className={styles.railMeta}>
                {ago(d.mtime)}
                {d.path === livePath && (
                  <span className={styles.badgeLive}>collecting</span>
                )}
              </span>
            </button>
          ))}
        </section>
      ))}
    </nav>
  );
}
