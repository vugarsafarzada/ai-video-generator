import { useEffect, useMemo, useState } from 'react';
import {
  deleteJob,
  downloadUrl,
  fetchHealth,
  fetchJob,
  fetchJobs,
  fetchModels,
  generateVideo,
  rerunJob,
} from './api';

const STATUS_LABEL = {
  queued: 'Queued',
  running: 'Running',
  succeeded: 'Succeeded',
  failed: 'Failed',
};

const DEFAULT_FORM = {
  prompt: '',
  negativePrompt: '',
  seed: '',
  fps: '8',
  durationSec: '2',
  width: '576',
  height: '320',
};

function App() {
  const [health, setHealth] = useState(null);
  const [models, setModels] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [selectedModelKey, setSelectedModelKey] = useState('');
  const [mode, setMode] = useState('text-to-video');
  const [form, setForm] = useState(DEFAULT_FORM);
  const [imageFile, setImageFile] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [activeJobId, setActiveJobId] = useState('');
  const [activeJob, setActiveJob] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const selectedModel = useMemo(
    () => models.find((item) => item.modelKey === selectedModelKey) || null,
    [models, selectedModelKey],
  );

  const modeSupported = selectedModel?.modeSupported || [];

  useEffect(() => {
    const loadInitial = async () => {
      try {
        const [healthPayload, modelPayload, jobsPayload] = await Promise.all([
          fetchHealth(),
          fetchModels(),
          fetchJobs({ limit: 30, offset: 0 }),
        ]);

        setHealth(healthPayload);
        setModels(modelPayload);
        setJobs(jobsPayload.items || []);

        if (modelPayload.length > 0) {
          const firstReady = modelPayload.find((item) => item.isReady);
          setSelectedModelKey(firstReady ? firstReady.modelKey : modelPayload[0].modelKey);
        }
      } catch (loadError) {
        setError(loadError.message);
      }
    };

    loadInitial();
  }, []);

  useEffect(() => {
    if (selectedModel && !selectedModel.modeSupported.includes(mode)) {
      setMode(selectedModel.modeSupported[0]);
    }
  }, [selectedModel, mode]);

  useEffect(() => {
    if (!activeJobId) {
      return undefined;
    }

    let cancelled = false;
    const tick = async () => {
      try {
        const job = await fetchJob(activeJobId);
        if (cancelled) {
          return;
        }
        setActiveJob(job);

        if (job.status === 'succeeded' || job.status === 'failed') {
          const jobsPayload = await fetchJobs({ limit: 30, offset: 0 });
          if (!cancelled) {
            setJobs(jobsPayload.items || []);
          }
        }
      } catch (pollError) {
        if (!cancelled) {
          setError(pollError.message);
        }
      }
    };

    tick();
    const intervalId = setInterval(tick, 1500);

    return () => {
      cancelled = true;
      clearInterval(intervalId);
    };
  }, [activeJobId]);

  const canGenerate =
    !!selectedModel &&
    selectedModel.isReady &&
    modeSupported.includes(mode) &&
    (mode !== 'text-to-video' || form.prompt.trim().length > 0) &&
    (mode !== 'image-to-video' || imageFile) &&
    !isSubmitting;

  const onFormChange = (key) => (event) => {
    setForm((prev) => ({ ...prev, [key]: event.target.value }));
  };

  const refreshJobs = async () => {
    const payload = await fetchJobs({ limit: 30, offset: 0 });
    setJobs(payload.items || []);
  };

  const submitGenerate = async (event) => {
    event.preventDefault();
    setError('');
    setNotice('');

    if (!selectedModel) {
      setError('Select a model first.');
      return;
    }

    const formData = new FormData();
    formData.append('prompt', form.prompt);
    formData.append('negativePrompt', form.negativePrompt);
    formData.append('modelKey', selectedModel.modelKey);
    formData.append('mode', mode);
    formData.append('seed', form.seed);
    formData.append('fps', form.fps);
    formData.append('durationSec', form.durationSec);
    formData.append('width', form.width);
    formData.append('height', form.height);

    if (imageFile) {
      formData.append('image', imageFile);
    }

    try {
      setIsSubmitting(true);
      const payload = await generateVideo(formData);
      setActiveJobId(payload.id);
      setNotice(`Job created: ${payload.id}`);
      await refreshJobs();
    } catch (submitError) {
      setError(submitError.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDeleteJob = async (jobId) => {
    try {
      await deleteJob(jobId);
      if (activeJobId === jobId) {
        setActiveJobId('');
        setActiveJob(null);
      }
      await refreshJobs();
    } catch (deleteError) {
      setError(deleteError.message);
    }
  };

  const handleRerun = async (jobId) => {
    try {
      const payload = await rerunJob(jobId);
      setActiveJobId(payload.id);
      setNotice(`Re-run created: ${payload.id}`);
      await refreshJobs();
    } catch (rerunError) {
      setError(rerunError.message);
    }
  };

  return (
    <div className="page-shell">
      <header className="hero">
        <h1>AI Video Generator</h1>
        <p>Prompt + optional image - queued generation - output in /outputs</p>
        <div className="health">
          <span className={`dot ${health?.ok ? 'ok' : 'bad'}`} />
          <span>API {health?.ok ? 'reachable' : 'not connected'}</span>
        </div>
      </header>

      <main className="grid">
        <section className="card form-card">
          <h2>Create Job</h2>
          <form onSubmit={submitGenerate}>
            <label>
              Model
              <select
                value={selectedModelKey}
                onChange={(event) => setSelectedModelKey(event.target.value)}
              >
                {models.map((model) => (
                  <option key={model.modelKey} value={model.modelKey}>
                    {model.displayName} ({model.modelKey})
                  </option>
                ))}
              </select>
            </label>

            <div className="inline-group">
              <button
                type="button"
                className={mode === 'text-to-video' ? 'pill active' : 'pill'}
                disabled={!modeSupported.includes('text-to-video')}
                onClick={() => setMode('text-to-video')}
              >
                text-to-video
              </button>
              <button
                type="button"
                className={mode === 'image-to-video' ? 'pill active' : 'pill'}
                disabled={!modeSupported.includes('image-to-video')}
                onClick={() => setMode('image-to-video')}
              >
                image-to-video
              </button>
            </div>

            {!selectedModel?.isReady && (
              <div className="warning-block">
                <strong>Model is not ready.</strong>
                <p>Missing files:</p>
                <ul>
                  {selectedModel?.missingFiles?.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            <label>
              Prompt
              <textarea
                value={form.prompt}
                onChange={onFormChange('prompt')}
                placeholder="Describe the video scene"
                rows={4}
              />
            </label>

            <label>
              Negative prompt (optional)
              <textarea
                value={form.negativePrompt}
                onChange={onFormChange('negativePrompt')}
                placeholder="Things to avoid"
                rows={2}
              />
            </label>

            <label className={mode === 'image-to-video' ? '' : 'disabled-label'}>
              Input image
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                disabled={mode !== 'image-to-video'}
                onChange={(event) => setImageFile(event.target.files?.[0] || null)}
              />
            </label>

            <details>
              <summary>Advanced settings</summary>
              <div className="advanced-grid">
                <label>
                  Seed
                  <input type="number" value={form.seed} onChange={onFormChange('seed')} />
                </label>
                <label>
                  FPS
                  <input type="number" value={form.fps} onChange={onFormChange('fps')} />
                </label>
                <label>
                  Duration (sec)
                  <input
                    type="number"
                    value={form.durationSec}
                    onChange={onFormChange('durationSec')}
                  />
                </label>
                <label>
                  Width
                  <input type="number" value={form.width} onChange={onFormChange('width')} />
                </label>
                <label>
                  Height
                  <input type="number" value={form.height} onChange={onFormChange('height')} />
                </label>
              </div>
            </details>

            <button type="submit" className="generate-btn" disabled={!canGenerate}>
              {isSubmitting ? 'Submitting...' : 'Generate'}
            </button>
          </form>

          {error && <div className="error-box">{error}</div>}
          {notice && <div className="notice-box">{notice}</div>}
        </section>

        <section className="card result-card">
          <h2>Job Status</h2>
          {!activeJob && <p>No active job selected.</p>}
          {activeJob && (
            <>
              <div className="status-line">
                <span className={`status status-${activeJob.status}`}>{STATUS_LABEL[activeJob.status]}</span>
                <span className="mono">{activeJob.id}</span>
              </div>

              <p className="mono">model: {activeJob.modelKey}</p>
              <p>mode: {activeJob.mode}</p>

              {activeJob.status === 'failed' && activeJob.error && (
                <div className="error-box">{activeJob.error}</div>
              )}

              {activeJob.status === 'succeeded' && (
                <div className="video-wrap">
                  <video controls src={downloadUrl(activeJob.id)} />
                  <a href={downloadUrl(activeJob.id, true)} className="download-link">
                    Download MP4
                  </a>
                </div>
              )}

              <div className="actions-inline">
                <button type="button" onClick={() => handleRerun(activeJob.id)}>
                  Re-run
                </button>
                <button type="button" onClick={() => handleDeleteJob(activeJob.id)}>
                  Delete
                </button>
              </div>
            </>
          )}
        </section>

        <section className="card history-card">
          <div className="history-header">
            <h2>History</h2>
            <button type="button" onClick={refreshJobs}>
              Refresh
            </button>
          </div>

          <div className="history-list">
            {jobs.length === 0 && <p>No jobs yet.</p>}
            {jobs.map((job) => (
              <div
                key={job.id}
                className={`history-item ${activeJobId === job.id ? 'active' : ''}`}
                onClick={() => {
                  setActiveJobId(job.id);
                  setActiveJob(job);
                }}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    setActiveJobId(job.id);
                    setActiveJob(job);
                  }
                }}
                role="button"
                tabIndex={0}
              >
                <div>
                  <strong>{job.modelKey}</strong>
                  <p className="mono small">{job.id}</p>
                </div>
                <div className={`status status-${job.status}`}>{STATUS_LABEL[job.status]}</div>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}

export default App;
