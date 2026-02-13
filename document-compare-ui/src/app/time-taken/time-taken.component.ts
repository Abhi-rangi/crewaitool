import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-time-taken',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './time-taken.component.html',
  styleUrls: ['./time-taken.component.css'],
})
export class TimeTakenComponent {
  @Input() durationMs: number | null = null;
  @Input() isRunning = false;

  get label(): string {
    if (this.isRunning) {
      return 'Comparison running...';
    }
    if (this.durationMs === null || this.durationMs === undefined) {
      return 'No recent run';
    }
    return `Last run: ${this.formatDuration(this.durationMs)}`;
  }

  private formatDuration(ms: number): string {
    if (ms < 1000) return `${ms.toFixed(0)} ms`;
    const seconds = ms / 1000;
    if (seconds < 60) return `${seconds.toFixed(1)} s`;
    const minutes = Math.floor(seconds / 60);
    const remaining = (seconds % 60).toFixed(1);
    return `${minutes}m ${remaining}s`;
  }
}
