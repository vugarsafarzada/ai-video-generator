export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed';

export type JobMode = 'text-to-video' | 'image-to-video';

export interface VideoJob {
  id: string;
  createdAt: string;
  updatedAt: string;
  status: JobStatus;
  mode: JobMode;
  modelKey: string;
  prompt: string;
  negativePrompt?: string | null;
  seed?: number | null;
  durationSec?: number;
  fps?: number;
  width?: number;
  height?: number;
  outputDir: string;
  outputVideoPath: string;
  error?: string | null;
  meta?: Record<string, unknown>;
}
