# Phase 1 OCR Benchmark Report

Generated: 2026-12-17 14:26:37

## Dataset Inventory

| File | Tags | Pages | Type |
|------|------|-------|------|
| inv_01_mixed_summary.pdf | arabic, mixed, digital | 1 | Digital |
| inv_02_arabic_scanned_A.pdf | arabic, scanned | 4 | Scanned |
| inv_03_arabic_scanned_B.pdf | arabic, scanned | 4 | Scanned |
| inv_04_arabic_scanned_C.pdf | arabic, scanned, multipage | 6 | Scanned |
| inv_05_arabic_scanned_D.pdf | arabic, scanned, multipage | 6 | Scanned |
| inv_06_arabic_scanned_E.pdf | arabic, scanned | 6 | Scanned |
| inv_07_mixed_scanned.pdf | arabic, mixed, scanned | 4 | Scanned |

## Per-Invoice Results

### inv_01_mixed_summary.pdf
Tags: `arabic, mixed, digital`  
Notes: 1-page summary sheet, vendor AlSaif, invoice list with numbers/amounts

**Page 1**

| Engine | Time (s) | Chars | CER | WER | RAM MB |
|--------|----------|-------|-----|-----|--------|
| pdfplumber | 0.0 | 0 | no GT | no GT | ? |
| tesseract | 0.43 | 224 | 1.000 | 1.000 | 18.0 |
| paddleocr_en | 4.42 | 1424 | 1.000 | 1.000 | 575.0 |
| paddleocr_ar | 2.36 | 1419 | 1.000 | 1.000 | 99.0 |

**Totals:**

| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |
|--------|----------------|--------------|---------|----------|
| tesseract | 0.43 | 0.43 | 1.000 | 1.000 |
| paddleocr_en | 4.42 | 4.42 | 1.000 | 1.000 |
| paddleocr_ar | 2.36 | 2.36 | 1.000 | 1.000 |

### inv_02_arabic_scanned_A.pdf
Tags: `arabic, scanned`  
Notes: 4-page scanned Arabic invoice, AlSaif transport

**Page 1**

| Engine | Time (s) | Chars | CER | WER | RAM MB |
|--------|----------|-------|-----|-----|--------|
| tesseract | 1.23 | 793 | 0.000 | 0.000 | -48.0 |
| paddleocr_en | 2.73 | 270 | 0.871 | 0.996 | 237.0 |
| paddleocr_ar | 1.34 | 510 | 0.838 | 0.993 | 1058.0 |

**Totals:**

| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |
|--------|----------------|--------------|---------|----------|
| tesseract | 1.23 | 1.23 | 0.000 | 0.000 |
| paddleocr_en | 2.73 | 2.73 | 0.871 | 0.996 |
| paddleocr_ar | 1.34 | 1.34 | 0.838 | 0.993 |

### inv_03_arabic_scanned_B.pdf
Tags: `arabic, scanned`  
Notes: 4-page scanned Arabic invoice, AlSaif transport

**Page 1**

| Engine | Time (s) | Chars | CER | WER | RAM MB |
|--------|----------|-------|-----|-----|--------|
| tesseract | 1.69 | 698 | 0.000 | 0.000 | -493.0 |
| paddleocr_en | 2.69 | 291 | 0.844 | 0.983 | 26.0 |
| paddleocr_ar | 1.48 | 448 | 0.838 | 0.983 | 39.0 |

**Totals:**

| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |
|--------|----------------|--------------|---------|----------|
| tesseract | 1.69 | 1.69 | 0.000 | 0.000 |
| paddleocr_en | 2.69 | 2.69 | 0.844 | 0.983 |
| paddleocr_ar | 1.48 | 1.48 | 0.838 | 0.983 |

### inv_04_arabic_scanned_C.pdf
Tags: `arabic, scanned, multipage`  
Notes: 6-page scanned Arabic invoice, AlSaif transport

**Page 1**

| Engine | Time (s) | Chars | CER | WER | RAM MB |
|--------|----------|-------|-----|-----|--------|
| tesseract | 1.46 | 849 | 0.000 | 0.000 | -73.0 |
| paddleocr_en | 2.98 | 303 | 0.871 | 0.996 | 24.0 |
| paddleocr_ar | 1.42 | 442 | 0.863 | 0.993 | 41.0 |

**Totals:**

| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |
|--------|----------------|--------------|---------|----------|
| tesseract | 1.46 | 1.46 | 0.000 | 0.000 |
| paddleocr_en | 2.98 | 2.98 | 0.871 | 0.996 |
| paddleocr_ar | 1.42 | 1.42 | 0.863 | 0.993 |

### inv_05_arabic_scanned_D.pdf
Tags: `arabic, scanned, multipage`  
Notes: 6-page scanned Arabic invoice, AlSaif transport

**Page 1**

| Engine | Time (s) | Chars | CER | WER | RAM MB |
|--------|----------|-------|-----|-----|--------|
| tesseract | 1.17 | 678 | 0.000 | 0.000 | -24.0 |
| paddleocr_en | 2.87 | 563 | 0.838 | 0.991 | -22.0 |
| paddleocr_ar | 1.37 | 538 | 0.841 | 0.996 | -29.0 |

**Totals:**

| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |
|--------|----------------|--------------|---------|----------|
| tesseract | 1.17 | 1.17 | 0.000 | 0.000 |
| paddleocr_en | 2.87 | 2.87 | 0.838 | 0.991 |
| paddleocr_ar | 1.37 | 1.37 | 0.841 | 0.996 |

### inv_06_arabic_scanned_E.pdf
Tags: `arabic, scanned`  
Notes: 6-page scanned Arabic invoice, AlSaif transport

**Page 1**

| Engine | Time (s) | Chars | CER | WER | RAM MB |
|--------|----------|-------|-----|-----|--------|
| tesseract | 1.34 | 781 | 0.000 | 0.000 | -26.0 |
| paddleocr_en | 2.8 | 299 | 0.867 | 0.993 | -56.0 |
| paddleocr_ar | 1.75 | 555 | 0.830 | 0.993 | -76.0 |

**Totals:**

| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |
|--------|----------------|--------------|---------|----------|
| tesseract | 1.34 | 1.34 | 0.000 | 0.000 |
| paddleocr_en | 2.8 | 2.8 | 0.867 | 0.993 |
| paddleocr_ar | 1.75 | 1.75 | 0.830 | 0.993 |

### inv_07_mixed_scanned.pdf
Tags: `arabic, mixed, scanned`  
Notes: 4-page scanned Arabic/mixed invoice, SAIFM company

**Page 1**

| Engine | Time (s) | Chars | CER | WER | RAM MB |
|--------|----------|-------|-----|-----|--------|
| tesseract | 1.89 | 1245 | 0.000 | 0.000 | -38.0 |
| paddleocr_en | 2.81 | 943 | 0.833 | 0.995 | 94.0 |
| paddleocr_ar | 0.95 | 398 | 0.885 | 0.998 | 0.0 |

**Totals:**

| Engine | Total Time (s) | Avg/page (s) | Avg CER | Avg WER |
|--------|----------------|--------------|---------|----------|
| tesseract | 1.89 | 1.89 | 0.000 | 0.000 |
| paddleocr_en | 2.81 | 2.81 | 0.833 | 0.995 |
| paddleocr_ar | 0.95 | 0.95 | 0.885 | 0.998 |

## Qwen3:4B Inference Performance

| num_predict | Time (s) | Done reason | JSON OK | VRAM (MiB) | GPU util% |
|-------------|----------|-------------|---------|------------|----------|
| num_predict_500 | 46.8 | length | NO | 2326 | 50 |
| num_predict_1000 | 51.1 | length | NO | 2326 | 45 |
| num_predict_1500 | 79.7 | length | NO | 2326 | 44 |

## Concurrent Workload (CPU OCR + GPU Ollama)

- **paddleocr_cpu_ram_mb**: 59.0
- **paddleocr_time_s**: 0.5
- **ollama_gpu_vram_mib**: 2326
- **ram_available_mb**: 1018.0
- **concurrent_safe**: True
- **note**: PaddleOCR runs on CPU, Ollama on GPU. No VRAM conflict. Concurrent execution is safe as long as RAM remains available.

## Recommended OCR Strategy

*To be filled after GT scoring is complete.*
*Edit the ground-truth files in `benchmark/ground_truth/` and re-run this script.*
