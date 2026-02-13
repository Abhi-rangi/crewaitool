export interface UploadedFile {
  id: string;
  originalName: string;
  sizeBytes: number;
  sizeMb: number;
  extension: string;
  uploadedAt: number;
  // OCR-related fields (optional for backward compatibility)
  hasRagIndex?: boolean;
  pdfTextLength?: number;
  imagesFound?: number;
  imagesProcessed?: number;
  imageTextLength?: number;
}

export interface ComparisonResult {
  markdown: string;
  fileA: UploadedFile;
  fileB: UploadedFile;
  model: string;
}

export interface QueryResult {
  answer: string;
  query: string;
  file: UploadedFile;
  model: string;
  contentSources?: {
    pdfTextAvailable: boolean;
    imagesProcessed: number;
    imageTextAvailable: boolean;
  };
}

export interface ProcessingInfo {
  pdfTextLength: number;
  imagesFound: number;
  imagesProcessed: number;
  imageTextLength: number;
}

export type CompareStreamEvent =
  | { type: 'status'; message: string; step?: string; elapsed_ms?: number }
  | { type: 'result'; payload: ComparisonResult; elapsed_ms?: number }
  | { type: 'done'; message?: string; elapsed_ms?: number }
  | { type: 'error'; message: string };

export type QueryStreamEvent =
  | { type: 'status'; message: string; step?: string; elapsed_ms?: number }
  | { type: 'result'; payload: QueryResult; elapsed_ms?: number }
  | { type: 'done'; message?: string; elapsed_ms?: number }
  | { type: 'error'; message: string };
