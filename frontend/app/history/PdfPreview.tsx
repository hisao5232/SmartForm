'use client';

import { useEffect, useRef, useState } from 'react';

interface PdfPreviewProps {
  src: string;
}

export default function PdfPreview({ src }: PdfPreviewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let loadingTask: { promise: Promise<any>; destroy: () => Promise<void> } | null = null;
    const renderTasks: Array<{ cancel: () => void }> = [];

    const renderPdf = async () => {
      const container = containerRef.current;
      if (!container) return;

      setLoading(true);
      setError(null);
      container.replaceChildren();

      try {
        const pdfjs = await import('pdfjs-dist');

        if (cancelled) return;

        pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

        loadingTask = pdfjs.getDocument({ url: src });
        const pdf = await loadingTask.promise;

        if (cancelled) return;

        for (let pageNumber = 1; pageNumber <= pdf.numPages; pageNumber++) {
          if (cancelled) return;

          const page = await pdf.getPage(pageNumber);
          const baseViewport = page.getViewport({ scale: 1 });
          const availableWidth = Math.max(container.clientWidth - 16, 200);
          const scale = availableWidth / baseViewport.width;
          const viewport = page.getViewport({ scale });

          const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
          const renderViewport = page.getViewport({
            scale: scale * pixelRatio,
          });

          const canvas = document.createElement('canvas');
          canvas.width = Math.ceil(renderViewport.width);
          canvas.height = Math.ceil(renderViewport.height);
          canvas.style.width = `${viewport.width}px`;
          canvas.style.height = `${viewport.height}px`;
          canvas.style.maxWidth = '100%';
          canvas.className = 'block h-auto rounded bg-white shadow-sm';

          container.appendChild(canvas);

          const renderTask = page.render({
            canvas,
            viewport: renderViewport,
          });

          renderTasks.push(renderTask);
          await renderTask.promise;
        }

        if (!cancelled) {
          setLoading(false);
        }
      } catch (err) {
        if (cancelled) return;

        console.error('PDF rendering error:', err);
        setError('PDFの表示に失敗しました。もう一度開き直してください。');
        setLoading(false);
      }
    };

    void renderPdf();

    return () => {
      cancelled = true;
      renderTasks.forEach((task) => task.cancel());
      if (loadingTask) {
        void loadingTask.destroy();
      }
    };
  }, [src]);

  return (
    <div className="w-full">
      {loading && (
        <p className="py-4 text-center text-sm text-slate-500">
          PDFを描画しています...
        </p>
      )}

      {error && (
        <p className="py-8 text-center text-sm text-red-600">
          {error}
        </p>
      )}

      <div
        ref={containerRef}
        className="flex w-full flex-col items-center gap-4 overflow-x-hidden"
      />
    </div>
  );
}
