import { CommonModule } from '@angular/common';
import { Component, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { firstValueFrom } from 'rxjs';
import DOMPurify from 'dompurify';
import { marked } from 'marked';

import { ComparisonService } from './services/comparison.service';
import { UploadedFile, QueryResult } from './models';
import { TimeTakenComponent } from './time-taken/time-taken.component';

marked.setOptions({ breaks: true });

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule, TimeTakenComponent],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent implements OnInit {
    title = 'Document Comparison';
    files: UploadedFile[] = [];
    selectedA?: UploadedFile;
    selectedB?: UploadedFile;

    comparisonMarkdown = '';
    comparisonHtml?: SafeHtml;

    // Query-related properties
    selectedForQuery?: UploadedFile;
    queryText = '';
    queryAnswer = '';
    queryHtml?: SafeHtml;
    isQuerying = false;
    queryStartedAt: number | null = null;
    queryDurationMs: number | null = null;
    lastQueryModel = '';
    queryContentSources?: { pdfTextAvailable: boolean; imagesProcessed: number; imageTextAvailable: boolean };

    isLoadingFiles = false;
    uploading = false;
    isComparing = false;
    statusMessage = '';
    errorMessage = '';
    lastModel = '';
    compareStartedAt: number | null = null;
    compareDurationMs: number | null = null;
    progressMessages: string[] = [];

    constructor(
      private readonly comparisonService: ComparisonService,
      private readonly sanitizer: DomSanitizer,
    ) {}

    ngOnInit(): void {
      this.refreshFiles();
    }

    async onFileInputChange(event: Event): Promise<void> {
      const input = event.target as HTMLInputElement;
      if (!input.files || !input.files.length) {
        return;
      }
      await this.uploadFiles(input.files);
      input.value = '';
    }

    setSelection(slot: 'A' | 'B', fileId?: string): void {
      const file = fileId ? this.getFileById(fileId) : undefined;
      if (slot === 'A') {
        this.selectedA = file;
      } else {
        this.selectedB = file;
      }
    }

    refreshFiles(): void {
      this.isLoadingFiles = true;
      this.comparisonService.listFiles().subscribe({
        next: (files) => {
          this.files = files;
          this.ensureSelectionsStillValid();
        },
        error: (err) => {
          this.errorMessage = this.extractError(err);
        },
        complete: () => (this.isLoadingFiles = false),
      });
    }

    compare(): void {
      if (!this.selectedA || !this.selectedB) {
        this.errorMessage = 'Select two files to compare.';
        return;
      }
      this.errorMessage = '';
      this.statusMessage = 'Running comparison... this may take a moment.';
      this.isComparing = true;
      this.compareStartedAt = performance.now();
      this.compareDurationMs = null;
      this.progressMessages = ['Starting comparison crew…'];
      this.renderMarkdown('');
      this.comparisonService.compare(this.selectedA.id, this.selectedB.id).subscribe({
        next: (result) => {
          if (this.compareStartedAt !== null) {
            this.compareDurationMs = performance.now() - this.compareStartedAt;
          }
          this.lastModel = result.model;
          this.renderMarkdown(result.markdown || 'No comparison output received.');
          this.statusMessage = 'Comparison finished.';
          this.pushProgress('Comparison finished.');
        },
        error: (err) => {
          if (this.compareStartedAt !== null) {
            this.compareDurationMs = performance.now() - this.compareStartedAt;
          }
          this.errorMessage = this.extractError(err);
          this.statusMessage = '';
        },
        complete: () => {
          this.isComparing = false;
        },
      });
    }

    downloadMarkdown(): void {
      if (!this.comparisonMarkdown) return;
      const blob = new Blob([this.comparisonMarkdown], { type: 'text/markdown' });
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = `comparison-${Date.now()}.md`;
      link.click();
      URL.revokeObjectURL(link.href);
    }

    isImageFile(file: UploadedFile): boolean {
      const imageExtensions = ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tiff', '.tif'];
      return imageExtensions.includes(file.extension?.toLowerCase() || '');
    }

    setQueryFile(fileId?: string): void {
      const file = fileId ? this.getFileById(fileId) : undefined;
      const previousFile = this.selectedForQuery;
      this.selectedForQuery = file;
      
      // Clear previous results when selecting a new file
      this.queryAnswer = '';
      this.queryHtml = undefined;
      this.queryContentSources = undefined;
      
      // Auto-extract text if an image is selected (and it's a new selection)
      if (file && this.isImageFile(file) && (!previousFile || previousFile.id !== file.id)) {
        // Small delay to let UI update
        setTimeout(() => {
          this.extractImageText();
        }, 100);
      }
    }

    extractOrQuery(): void {
      if (!this.selectedForQuery) {
        this.errorMessage = 'Select a file.';
        return;
      }

      // For images, automatically extract all text
      if (this.isImageFile(this.selectedForQuery)) {
        this.extractImageText();
      } else {
        // For documents, require a query
        if (!this.queryText.trim()) {
          this.errorMessage = 'Enter a query for documents.';
          return;
        }
        this.queryDocument();
      }
    }

    extractImageText(): void {
      if (!this.selectedForQuery) {
        return;
      }
      
      this.errorMessage = '';
      this.statusMessage = 'Extracting all text from image... this may take a moment.';
      this.isQuerying = true;
      this.queryStartedAt = performance.now();
      this.queryDurationMs = null;
      this.queryAnswer = '';
      this.queryHtml = undefined;

      // First try to get raw extracted text directly (bypasses RAG Tool chunking)
      const fileId = this.selectedForQuery?.id;
      if (!fileId) {
        this.isQuerying = false;
        this.errorMessage = 'No file selected.';
        return;
      }
      
      this.comparisonService.getExtractedText(fileId).subscribe({
        next: (result) => {
          if (result.extracted_text && result.extracted_text.trim()) {
            // Got raw text directly - no chunking issues
            if (this.queryStartedAt !== null) {
              this.queryDurationMs = performance.now() - this.queryStartedAt;
            }
            this.renderQueryAnswer(result.extracted_text);
            this.statusMessage = `Text extraction finished (${result.text_length.toLocaleString()} characters).`;
            this.isQuerying = false;
          } else {
            // Fallback to query method if direct extraction returns empty
            if (!this.selectedForQuery) {
              this.isQuerying = false;
              return;
            }
            const extractQuery = 'Extract all text from this image. Include everything: main content, UI elements, labels, buttons, metadata, file names, dates, numbers, and any other text that appears in the image.';
            this.comparisonService.query(this.selectedForQuery.id, extractQuery).subscribe({
              next: (queryResult: QueryResult) => {
                if (this.queryStartedAt !== null) {
                  this.queryDurationMs = performance.now() - this.queryStartedAt;
                }
                this.lastQueryModel = queryResult.model;
                this.queryContentSources = queryResult.contentSources;
                this.renderQueryAnswer(queryResult.answer);
                this.statusMessage = 'Text extraction finished.';
                this.isQuerying = false;
              },
              error: (err) => {
                if (this.queryStartedAt !== null) {
                  this.queryDurationMs = performance.now() - this.queryStartedAt;
                }
                this.errorMessage = this.extractError(err);
                this.statusMessage = '';
                this.isQuerying = false;
              },
            });
          }
        },
        error: (err) => {
          // If direct extraction fails, fallback to query method
          if (!this.selectedForQuery) {
            this.isQuerying = false;
            return;
          }
          const extractQuery = 'Extract all text from this image. Include everything: main content, UI elements, labels, buttons, metadata, file names, dates, numbers, and any other text that appears in the image.';
          this.comparisonService.query(this.selectedForQuery.id, extractQuery).subscribe({
            next: (queryResult: QueryResult) => {
              if (this.queryStartedAt !== null) {
                this.queryDurationMs = performance.now() - this.queryStartedAt;
              }
              this.lastQueryModel = queryResult.model;
              this.queryContentSources = queryResult.contentSources;
              this.renderQueryAnswer(queryResult.answer);
              this.statusMessage = 'Text extraction finished.';
              this.isQuerying = false;
            },
            error: (queryErr) => {
              if (this.queryStartedAt !== null) {
                this.queryDurationMs = performance.now() - this.queryStartedAt;
              }
              this.errorMessage = this.extractError(queryErr);
              this.statusMessage = '';
              this.isQuerying = false;
            },
          });
        },
      });
    }

    queryDocument(): void {
      if (!this.selectedForQuery || !this.queryText.trim()) {
        this.errorMessage = 'Select a file and enter a query.';
        return;
      }
      this.errorMessage = '';
      this.statusMessage = 'Processing query... this may take a moment.';
      this.isQuerying = true;
      this.queryStartedAt = performance.now();
      this.queryDurationMs = null;
      this.queryAnswer = '';
      this.queryHtml = undefined;

      this.comparisonService.query(this.selectedForQuery.id, this.queryText.trim()).subscribe({
        next: (result: QueryResult) => {
          if (this.queryStartedAt !== null) {
            this.queryDurationMs = performance.now() - this.queryStartedAt;
          }
          this.lastQueryModel = result.model;
          this.queryContentSources = result.contentSources;
          this.renderQueryAnswer(result.answer);
          this.statusMessage = 'Query finished.';
        },
        error: (err) => {
          if (this.queryStartedAt !== null) {
            this.queryDurationMs = performance.now() - this.queryStartedAt;
          }
          this.errorMessage = this.extractError(err);
          this.statusMessage = '';
        },
        complete: () => {
          this.isQuerying = false;
        },
      });
    }

    private renderQueryAnswer(answer: string): void {
      this.queryAnswer = answer;
      const rawHtml = marked.parse(answer) as string;
      const clean = DOMPurify.sanitize(rawHtml);
      this.queryHtml = this.sanitizer.bypassSecurityTrustHtml(clean);
    }

    get hasQueryResult(): boolean {
      return !!this.queryAnswer;
    }

    formatSize(file: UploadedFile): string {
      if (file.sizeMb >= 1) {
        return `${file.sizeMb.toFixed(2)} MB`;
      }
      return `${file.sizeBytes} bytes`;
    }

    getProcessingInfo(file: UploadedFile): string {
      const parts: string[] = [];
      const isImage = ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tiff', '.tif'].includes(file.extension?.toLowerCase() || '');
      
      if (isImage) {
        // For images, show OCR processing info
        if (file.imagesProcessed !== undefined && file.imagesProcessed > 0) {
          parts.push(`OCR: ${file.imageTextLength?.toLocaleString() || 0} chars extracted`);
        } else {
          parts.push('OCR: Not processed');
        }
      } else {
        // For PDFs and text files
        if (file.pdfTextLength !== undefined && file.pdfTextLength > 0) {
          parts.push(`Text: ${file.pdfTextLength.toLocaleString()} chars`);
        }
        if (file.imagesProcessed !== undefined && file.imagesProcessed > 0) {
          parts.push(`${file.imagesProcessed} image${file.imagesProcessed !== 1 ? 's' : ''} processed`);
        }
      }
      return parts.length > 0 ? parts.join(' • ') : '';
    }

    get hasResult(): boolean {
      return !!this.comparisonMarkdown;
    }

    trackById(_: number, file: UploadedFile): string {
      return file.id;
    }

    private renderMarkdown(markdown: unknown): void {
      const text =
        typeof markdown === 'string'
          ? markdown
          : markdown
          ? JSON.stringify(markdown, null, 2)
          : '';

      this.comparisonMarkdown = text;
      const rawHtml = marked.parse(text) as string;
      const clean = DOMPurify.sanitize(rawHtml);
      this.comparisonHtml = this.sanitizer.bypassSecurityTrustHtml(clean);
    }

    private pushProgress(msg: string): void {
      if (!msg) return;
      if (this.progressMessages.length && this.progressMessages[this.progressMessages.length - 1] === msg) {
        return;
      }
      this.progressMessages = [...this.progressMessages, msg];
    }

    private async uploadFiles(fileList: FileList): Promise<void> {
      const files = Array.from(fileList);
      this.uploading = true;
      this.errorMessage = '';

      try {
        for (const file of files) {
          const uploaded = await firstValueFrom(this.comparisonService.upload(file));
          this.files = [uploaded, ...this.files.filter((f) => f.id !== uploaded.id)];
          if (!this.selectedA) {
            this.selectedA = uploaded;
          } else if (!this.selectedB) {
            this.selectedB = uploaded;
          }
        }
      } catch (err) {
        this.errorMessage = this.extractError(err);
      } finally {
        this.uploading = false;
      }
    }

    private ensureSelectionsStillValid(): void {
      if (this.selectedA && !this.getFileById(this.selectedA.id)) {
        this.selectedA = undefined;
      }
      if (this.selectedB && !this.getFileById(this.selectedB.id)) {
        this.selectedB = undefined;
      }
    }

    private getFileById(fileId: string): UploadedFile | undefined {
      return this.files.find((file) => file.id === fileId);
    }

    private extractError(err: unknown): string {
      if (typeof err === 'string') return err;
      const maybeError: any = err;
      const detail =
        maybeError?.error?.detail ||
        maybeError?.message ||
        maybeError?.statusText ||
        'Something went wrong. Please try again.';
      return typeof detail === 'string' ? detail : 'Request failed.';
    }
}
