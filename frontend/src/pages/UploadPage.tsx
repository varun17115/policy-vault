import React, { useCallback, useState } from "react";
import { useNavigate } from "react-router-dom";
import { UploadCloud, FileText, CheckCircle2, AlertCircle, X } from "lucide-react";
import { api } from "@/api/client";
import { useToast } from "@/components/ui/Toast";

interface UploadResultItem {
  document_uuid: string;
  original_filename: string;
  file_size_bytes: number;
  page_count: number;
  processing_status: string;
  is_duplicate: boolean;
}

export function UploadPage() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [results, setResults] = useState<UploadResultItem[]>([]);
  const [errors, setErrors] = useState<{ filename: string; error: string }[]>([]);

  const addFiles = useCallback((files: FileList | File[]) => {
    const pdfs = Array.from(files).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (pdfs.length < files.length) {
      toast("Only .pdf files were added", "error");
    }
    setSelectedFiles((prev) => [...prev, ...pdfs]);
  }, [toast]);

  const handleUpload = async () => {
    if (selectedFiles.length === 0) return;
    setUploading(true);
    setProgress(0);
    setResults([]);
    setErrors([]);

    const formData = new FormData();
    selectedFiles.forEach((f) => formData.append("files", f));

    try {
      const res = await api.post("/documents/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (evt) => {
          if (evt.total) {
            setProgress(Math.round((evt.loaded / evt.total) * 100));
          }
        },
      });
      setResults(res.data.uploaded || []);
      setErrors(res.data.errors || []);
      setSelectedFiles([]);
      toast(`Uploaded ${res.data.uploaded?.length || 0} document(s)`);
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Upload failed", "error");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Upload Insurance Documents</h1>
        <p className="text-sm text-slate-500">
          Upload single or multiple PDF policies and quotations for automatic OCR extraction.
        </p>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (e.dataTransfer.files) addFiles(e.dataTransfer.files);
        }}
        className={`rounded-2xl border-2 border-dashed p-10 text-center transition-colors ${
          dragging ? "border-blue-500 bg-blue-50" : "border-slate-300 bg-white"
        }`}
      >
        <UploadCloud className="mx-auto h-10 w-10 text-blue-600 mb-3" />
        <p className="text-sm font-medium text-slate-800">Drag and drop PDF files here</p>
        <p className="text-xs text-slate-500 mt-1">Supports digital and scanned multi-page PDFs up to 25 MB</p>
        <label className="mt-4 inline-block cursor-pointer rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700">
          Browse PDF Files
          <input
            type="file"
            accept=".pdf,application/pdf"
            multiple
            className="hidden"
            onChange={(e) => e.target.files && addFiles(e.target.files)}
          />
        </label>
      </div>

      {selectedFiles.length > 0 && (
        <div className="rounded-xl bg-white border border-slate-200 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-800">
              Selected Files ({selectedFiles.length})
            </h2>
            <button
              type="button"
              onClick={handleUpload}
              disabled={uploading}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {uploading ? `Uploading (${progress}%)...` : "Start Upload & OCR"}
            </button>
          </div>

          {uploading && (
            <div className="w-full bg-slate-100 rounded-full h-2">
              <div className="bg-blue-600 h-2 rounded-full transition-all" style={{ width: `${progress}%` }} />
            </div>
          )}

          <ul className="divide-y divide-slate-100">
            {selectedFiles.map((f, idx) => (
              <li key={idx} className="flex items-center justify-between py-2 text-sm">
                <div className="flex items-center gap-2 text-slate-700">
                  <FileText className="h-4 w-4 text-slate-400" />
                  <span>{f.name}</span>
                  <span className="text-xs text-slate-400">({(f.size / 1024).toFixed(1)} KB)</span>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedFiles((prev) => prev.filter((_, i) => i !== idx))}
                  className="text-slate-400 hover:text-red-600"
                >
                  <X className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {results.length > 0 && (
        <div className="rounded-xl bg-white border border-slate-200 p-4 space-y-2">
          <h2 className="text-sm font-semibold text-emerald-700 flex items-center gap-1.5">
            <CheckCircle2 className="h-4 w-4" /> Upload Results
          </h2>
          <div className="divide-y divide-slate-100">
            {results.map((r) => (
              <div key={r.document_uuid} className="py-2 flex items-center justify-between text-sm">
                <div>
                  <span className="font-medium text-slate-800">{r.original_filename}</span>
                  <span className="ml-2 text-xs text-slate-500">
                    {r.page_count} page(s) • {r.processing_status}
                  </span>
                  {r.is_duplicate && (
                    <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                      DUPLICATE
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => navigate("/upload-history")}
                  className="text-xs font-medium text-blue-600 hover:underline"
                >
                  View in History
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {errors.length > 0 && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-4 space-y-1.5">
          <h2 className="text-sm font-semibold text-red-700 flex items-center gap-1.5">
            <AlertCircle className="h-4 w-4" /> Failed Files
          </h2>
          {errors.map((e, i) => (
            <div key={i} className="text-xs text-red-700">
              <strong>{e.filename}:</strong> {e.error}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
