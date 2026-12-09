import { Download, X } from 'lucide-react';

interface ContactSheetModalProps {
  dataUrl: string | null;
  onClose: () => void;
}

export function ContactSheetModal({ dataUrl, onClose }: ContactSheetModalProps) {
  if (!dataUrl) return null;

  const handleDownload = () => {
    const link = document.createElement('a');
    link.href = dataUrl;
    link.download = 'deconstructia-chili-egg-rice-contact-sheet.png';
    link.click();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="contact-sheet-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 sm:p-6"
    >
      <div className="w-full max-w-4xl rounded-lg bg-[#141720] border border-[#2c3245] overflow-hidden">
        <div className="flex items-center justify-between gap-4 px-5 py-4 border-b border-[#262b3a]">
          <div>
            <h2 id="contact-sheet-title" className="text-base font-semibold text-[#f3f1ea]">
              QA Contact Sheet (8 Key Frames · 270×480 Native)
            </h2>
            <p className="text-xs text-[#8d94a8] mt-0.5">
              Generated directly from the Three.js pixel pipeline with bar and second captions.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleDownload}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-md bg-[#f5b82e] text-[#0e1016] hover:bg-[#ffc647] transition-colors whitespace-nowrap"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Download PNG</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close contact sheet preview"
              className="p-2 rounded-md border border-[#2c3245] text-[#b8bece] hover:text-[#f3f1ea] hover:border-[#4c5570] transition-colors"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="p-5 bg-[#0b0d13] max-h-[75vh] overflow-auto flex justify-center">
          <img
            src={dataUrl}
            alt="Eight-frame pixel-art recipe reel QA contact sheet"
            className="pixel-canvas max-w-full h-auto border border-[#262b3a]"
          />
        </div>
      </div>
    </div>
  );
}
