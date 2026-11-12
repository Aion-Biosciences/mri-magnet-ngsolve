// Geometry-only display requests never enter RecipeDraft's certified preview.
export class LivePreview {
  constructor({request, result, error, pending, delay = 400}) {
    Object.assign(this, {request, result, error, pending, delay});
    this.current = null;
    this.timer = null;
    this.running = false;
    this.ready = false;
  }
  schedule(key, payload) {
    if (this.current?.key === key) return;
    clearTimeout(this.timer);
    this.current = {key, payload};
    this.ready = false;
    this.pending?.();
    this.timer = setTimeout(() => { this.ready = true; this.run(); }, this.delay);
  }
  cancel() {
    clearTimeout(this.timer);
    this.current = null;
    this.ready = false;
  }
  async run() {
    if (this.running || !this.ready || !this.current) return;
    const job = this.current;
    this.ready = false;
    this.running = true;
    try {
      const response = await this.request(job.payload());
      if (this.current === job) this.result(response);
    } catch (error) {
      if (this.current === job) this.error(error);
    } finally {
      this.running = false;
      if (this.ready) this.run();
    }
  }
}
