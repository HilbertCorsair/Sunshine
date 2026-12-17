import '@h5web/lib/styles.css';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { dataApi } from './api';
import DatasetRail from './DatasetRail';
import styles from './DataViewer.module.css';
import ImageStage from './ImageStage';
import Inspector from './Inspector';
import PeakView from './PeakView';
import {
  datasetName,
  folderOf,
  RAIL_MAX,
  RAIL_MIN,
  useAsync,
  usePrefs,
  useViewParams,
} from './state';
import Timeline from './Timeline';

const LIVE_MIN_INTERVAL = 500; // ms between jumps while following the detector

const LIVE_POLL = 500; // ms between looks at the server's live feed

/** The newest "data file written" announcement of a running collection. */
function useLive() {
  const [live, setLive] = useState(null);
  useEffect(() => {
    let mounted = true;
    let timer;
    let seq; // of the last announcement seen; undefined before the first answer
    async function look() {
      try {
        const ann = await dataApi.live();
        if (mounted && ann && ann.seq !== seq) {
          // what was announced before the page opened only marks the dataset
          // being written; the page must not jump until the detector writes again
          setLive({ ...ann, stale: seq === undefined });
        }
        seq = ann ? ann.seq : null;
      } catch {
        // server stopped or restarting: look again later
      }
      if (mounted) {
        timer = globalThis.setTimeout(look, LIVE_POLL);
      }
    }
    look();
    return () => {
      mounted = false;
      globalThis.clearTimeout(timer);
    };
  }, []);
  return live;
}

function railWidth(px) {
  return Math.min(RAIL_MAX, Math.max(RAIL_MIN, Math.round(px)));
}

/** The right edge of the dataset panel: drag it to change the width. */
function RailResize({ onResized }) {
  const drag = useRef(null);
  function end() {
    if (drag.current && drag.current.width !== drag.current.from) {
      onResized(drag.current.width);
    }
    drag.current = null;
  }
  return (
    <div
      className={styles.railResize}
      title="Drag to resize"
      onPointerDown={(e) => {
        if (e.button !== 0) {
          return;
        }
        e.preventDefault(); // no text selection
        e.currentTarget.setPointerCapture(e.pointerId);
        const app = e.currentTarget.parentElement;
        const from = Number.parseInt(app.style.getPropertyValue('--rail'), 10);
        drag.current = { app, from, width: from, x: e.clientX };
      }}
      onPointerMove={(e) => {
        const d = drag.current;
        if (d) {
          // only the style while dragging; the preference is saved at the end
          d.width = railWidth(d.from + e.clientX - d.x);
          d.app.style.setProperty('--rail', `${d.width}px`);
        }
      }}
      onLostPointerCapture={end}
    />
  );
}

export default function DataViewer() {
  const { path, frame, count: wanted, selection, update } = useViewParams();
  const [searchParams] = useSearchParams();
  const root = searchParams.get('root') || (path ? folderOf(path) : '');
  const [prefs, setPrefs] = usePrefs();
  const [customDomain, setCustomDomain] = useState(null);
  const live = useLive();
  // during a collection, a sum holds only the frames written so far
  const count =
    live && live.master === path && frame <= live.last
      ? Math.min(wanted, live.last - frame + 1)
      : wanted;
  const [railRefresh, setRailRefresh] = useState(0);

  const meta = useAsync(path ? () => dataApi.meta(path) : null, [path]);
  const hist = useAsync(
    path ? () => dataApi.histogram(path, frame, count) : null,
    [path, frame, count],
  );
  const spots = useAsync(
    path && prefs.showSpots ? () => dataApi.spots(path, frame, count) : null,
    [path, frame, count, prefs.showSpots],
  );

  useEffect(() => setCustomDomain(null), [path]);

  // follow the collection: open the dataset being written and its newest frame
  const lastJump = useRef(0);
  const seenMasters = useRef(new Set());
  useEffect(() => {
    if (!live) {
      return undefined;
    }
    if (!seenMasters.current.has(live.master)) {
      seenMasters.current.add(live.master);
      setRailRefresh((n) => n + 1);
    }
    if (!prefs.follow || live.stale) {
      return undefined;
    }
    function jump() {
      lastJump.current = Date.now();
      // a sum of frames ends on the newest one: the next ones are not written yet
      const newest = Math.max(1, live.last - wanted + 1);
      if (live.master === path) {
        update({ frame: newest });
        return;
      }
      const folder = folderOf(live.master);
      // the panel moves to the new dataset, unless it lists it already
      const listed = prefs.deep && root && folder.startsWith(`${root}/`);
      update({
        path: live.master,
        frame: newest,
        root: listed ? root : folder,
      });
    }
    const wait = LIVE_MIN_INTERVAL - (Date.now() - lastJump.current);
    if (wait <= 0) {
      jump();
      return undefined;
    }
    const t = globalThis.setTimeout(jump, wait);
    return () => globalThis.clearTimeout(t);
    // only a new announcement or switching follow on may jump
  }, [live, prefs.follow]);

  // colour limits: the user's, else from this frame's histogram percentiles
  const domain = useMemo(() => {
    const p = hist.data && hist.data.p;
    const autoMax =
      p && p[prefs.autoLevel] ? Math.max(p[prefs.autoLevel], 2) : 100;
    const lo = customDomain ? customDomain[0] : 0;
    const hi = customDomain ? customDomain[1] : autoMax;
    return [lo, Math.max(hi, lo + 1)];
  }, [hist.data, customDomain, prefs.autoLevel]);

  const setFrame = useCallback((f) => update({ frame: f }), [update]);
  const setCount = useCallback((c) => update({ count: c }), [update]);
  const select = useCallback((s) => update({ selection: s }), [update]);
  const open = useCallback(
    (p, folder) => update({ path: p, root: folder }),
    [update],
  );
  const browse = useCallback((folder) => update({ root: folder }), [update]);

  const name = path ? datasetName(path) : null;
  useEffect(() => {
    document.title = name ? `${name} – Sunshine` : 'Sunshine';
  }, [name]);
  const m = meta.data;
  const liveHere = live && m && live.master === m.path ? live : null;

  let stage;
  if (m) {
    stage = (
      <ImageStage
        meta={m}
        frame={Math.min(frame, m.nframes)}
        count={count}
        following={Boolean(
          prefs.follow && live && !live.stale && live.master === m.path,
        )}
        domain={domain}
        prefs={prefs}
        spots={spots.data}
        selection={selection}
        onSelect={select}
      />
    );
  } else if (meta.loading) {
    stage = (
      <div className={`${styles.stage} ${styles.stageEmpty}`}>
        <div className={styles.loader} />
      </div>
    );
  } else {
    stage = (
      <div className={`${styles.stage} ${styles.stageEmpty}`}>
        <div className={styles.empty}>
          <div className={styles.emptyTitle}>
            {meta.error ? 'Cannot open this dataset' : 'Choose a dataset'}
          </div>
          <p>
            {meta.error
              ? meta.error.message
              : 'Pick a dataset on the left. While a collection runs, “Follow live” shows each new frame.'}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      className={styles.app}
      data-theme={prefs.theme}
      style={{ '--rail': `${railWidth(prefs.railWidth)}px` }}
    >
      <header className={styles.topbar}>
        <div className={styles.crumbs} title={path || ''}>
          {name ? (
            <>
              <b>{name}</b>
              <span className={styles.muted}>
                {path.split('/').slice(-3, -1).join(' / ')}
              </span>
            </>
          ) : (
            <span className={styles.muted}>No dataset open</span>
          )}
        </div>
        <div className={styles.topActions}>
          {m && (
            <span className={styles.pill}>
              {m.nframes} frames · {m.nx}×{m.ny}
            </span>
          )}
          <button
            type="button"
            className={styles.iconBtn}
            title="Theme"
            onClick={() =>
              setPrefs({ theme: prefs.theme === 'dark' ? 'light' : 'dark' })
            }
          >
            {prefs.theme === 'dark' ? '☀' : '☾'}
          </button>
        </div>
      </header>

      <DatasetRail
        root={root}
        path={path}
        livePath={live && live.master}
        refresh={railRefresh}
        deep={prefs.deep}
        setDeep={(b) => setPrefs({ deep: b })}
        onBrowse={browse}
        onOpen={open}
      />
      <RailResize onResized={(w) => setPrefs({ railWidth: w })} />

      <main className={styles.centre}>
        {stage}
        {m && (
          <Timeline
            meta={m}
            frame={Math.min(frame, m.nframes)}
            count={wanted}
            setFrame={setFrame}
            setCount={setCount}
            live={liveHere}
            follow={prefs.follow}
            setFollow={(b) => setPrefs({ follow: b })}
          />
        )}
      </main>

      {m && (
        <aside className={styles.side}>
          <PeakView
            meta={m}
            frame={Math.min(frame, m.nframes)}
            count={count}
            selection={selection}
            prefs={prefs}
            setPrefs={setPrefs}
            onClose={() => select(null)}
          />
          <Inspector
            meta={m}
            hist={hist.data}
            domain={domain}
            customDomain={customDomain}
            setCustomDomain={setCustomDomain}
            prefs={prefs}
            setPrefs={setPrefs}
          />
        </aside>
      )}
    </div>
  );
}
