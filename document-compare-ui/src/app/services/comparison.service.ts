import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { map, Observable } from 'rxjs';

import { CompareStreamEvent, ComparisonResult, UploadedFile, QueryResult, QueryStreamEvent, ProcessingInfo } from '../models';

@Injectable({ providedIn: 'root' })
export class ComparisonService {
  private readonly apiBaseUrl = '/api';

  constructor(private readonly http: HttpClient) {}

  upload(file: File, model?: string): Observable<UploadedFile> {
    const formData = new FormData();
    formData.append('file', file, file.name);
    if (model) {
      formData.append('model', model);
    }

    return this.http
      .post<{ file: any; processing_info?: ProcessingInfo }>(`${this.apiBaseUrl}/upload`, formData)
      .pipe(
        map((response) => {
          const uploadedFile = this.toUploadedFile(response.file);
          // Merge processing info if available (from OCR-enabled API)
          if (response.processing_info) {
            uploadedFile.pdfTextLength = response.processing_info.pdfTextLength;
            uploadedFile.imagesFound = response.processing_info.imagesFound;
            uploadedFile.imagesProcessed = response.processing_info.imagesProcessed;
            uploadedFile.imageTextLength = response.processing_info.imageTextLength;
            uploadedFile.hasRagIndex = true;
          }
          return uploadedFile;
        })
      );
  }

  listFiles(): Observable<UploadedFile[]> {
    return this.http.get<{ files: any[] }>(`${this.apiBaseUrl}/files`).pipe(
      map((response) =>
        (response.files || [])
          .map((file) => this.toUploadedFile(file))
          .filter((file) => this.isAllowedExtension(file.extension)),
      ),
    );
  }

  compare(fileAId: string, fileBId: string, model?: string): Observable<ComparisonResult> {
    const body: { file_a_id: string; file_b_id: string; model?: string } = {
      file_a_id: fileAId,
      file_b_id: fileBId,
      model,
    };

    return this.http.post<any>(`${this.apiBaseUrl}/compare`, body).pipe(
      map((response) => ({
        markdown:
          typeof response.markdown === 'string'
            ? response.markdown
            : response?.markdown?.output ||
              response?.markdown?.result ||
              response?.markdown?.raw ||
              JSON.stringify(response.markdown ?? ''),
        model: response.model,
        fileA: this.toUploadedFile(response.file_a),
        fileB: this.toUploadedFile(response.file_b),
      })),
    );
  }

  compareStream(fileAId: string, fileBId: string, model?: string): Observable<CompareStreamEvent> {
    const params = new URLSearchParams({ file_a_id: fileAId, file_b_id: fileBId });
    if (model) params.set('model', model);
    const url = `${this.apiBaseUrl}/compare/stream?${params.toString()}`;

    return new Observable<CompareStreamEvent>((observer) => {
      const source = new EventSource(url);

      const parse = (event: MessageEvent): any => {
        try {
          return JSON.parse(event.data);
        } catch {
          return { message: event.data };
        }
      };

      const onStatus = (event: MessageEvent) => observer.next({ type: 'status', ...parse(event) });

      const onResult = (event: MessageEvent) => {
        const parsed = parse(event) || {};
        observer.next({
          type: 'result',
          payload: {
            markdown: parsed.markdown || '',
            model: parsed.model,
            fileA: this.toUploadedFile(parsed.file_a),
            fileB: this.toUploadedFile(parsed.file_b),
          },
          elapsed_ms: parsed.elapsed_ms,
        });
      };

      const onDone = (event: MessageEvent) => {
        const parsed = parse(event) || {};
        observer.next({ type: 'done', message: parsed.message, elapsed_ms: parsed.elapsed_ms });
        observer.complete();
        source.close();
      };

      const onError = (event: Event) => {
        observer.next({ type: 'error', message: 'Stream connection lost or failed.' });
        observer.error(event);
        source.close();
      };

      source.addEventListener('status', onStatus as EventListener);
      source.addEventListener('result', onResult as EventListener);
      source.addEventListener('done', onDone as EventListener);
      source.addEventListener('error', onError as EventListener);
      source.onmessage = (event) => onStatus(event as MessageEvent);

      return () => {
        source.removeEventListener('status', onStatus as EventListener);
        source.removeEventListener('result', onResult as EventListener);
        source.removeEventListener('done', onDone as EventListener);
        source.removeEventListener('error', onError as EventListener);
        source.close();
      };
    });
  }

  private isAllowedExtension(ext: string): boolean {
    const allowed = ['.pdf', '.txt', '.md', '.rtf', '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tiff', '.tif'];
    return allowed.includes(ext?.toLowerCase?.() ?? '');
  }

  query(fileId: string, query: string, model?: string): Observable<QueryResult> {
    const body: { file_id: string; query: string; model?: string } = {
      file_id: fileId,
      query: query,
      model,
    };

    return this.http.post<any>(`${this.apiBaseUrl}/query`, body).pipe(
      map((response) => ({
        answer: response.answer || '',
        query: response.query || query,
        file: this.toUploadedFile(response.file),
        model: response.model || '',
        contentSources: response.content_sources || response.contentSources,
      })),
    );
  }

  getExtractedText(fileId: string): Observable<{ extracted_text: string; text_length: number; is_image: boolean }> {
    return this.http.get<any>(`${this.apiBaseUrl}/files/${fileId}/extracted-text`).pipe(
      map((response) => ({
        extracted_text: response.extracted_text || '',
        text_length: response.text_length || 0,
        is_image: response.is_image || false,
      })),
    );
  }

  // Note: Query streaming is available but not implemented in the UI yet
  // The regular query() method works well for most use cases

  private toUploadedFile(raw: any): UploadedFile {
    if (!raw) {
      return {
        id: 'unknown',
        originalName: 'Unknown',
        sizeBytes: 0,
        sizeMb: 0,
        extension: '',
        uploadedAt: Date.now(),
      };
    }

    return {
      id: raw.id,
      originalName: raw.original_name || raw.originalName || 'unknown',
      sizeBytes: raw.size_bytes ?? raw.sizeBytes ?? 0,
      sizeMb: raw.size_mb ?? raw.sizeMb ?? 0,
      extension: raw.extension ?? '',
      uploadedAt: raw.uploaded_at ?? raw.uploadedAt ?? Date.now(),
      hasRagIndex: raw.has_rag_index ?? raw.hasRagIndex,
      pdfTextLength: raw.pdf_text_length ?? raw.pdfTextLength,
      imagesFound: raw.images_found ?? raw.imagesFound,
      imagesProcessed: raw.images_processed ?? raw.imagesProcessed,
      imageTextLength: raw.image_text_length ?? raw.imageTextLength,
    };
  }
}
