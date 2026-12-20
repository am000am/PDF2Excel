# Phase 2 Preprocessing Experiment Report

Generated: 2026-12-17 14:52:32

## Pipeline Descriptions

- **original**: No preprocessing — baseline
- **pipeline_A**: Autocontrast + unsharp mask (lightweight)
- **pipeline_B**: Table-line removal (inpaint) + Sauvola binarisation
- **pipeline_C**: Table-line removal + adaptive threshold + median denoise
- **pipeline_D**: CLAHE equalisation + Otsu binarisation
- **pipeline_E**: Deskew + autocontrast + unsharp mask
- **pipeline_F**: Deskew + line removal + Sauvola + median denoise (most aggressive)

## inv_01_mixed_summary.pdf
Tags: `arabic, mixed, scanned`  |  summary sheet  |  1659×2356 px

Line coverage: H=0.45%  V=0.56%  Total=1.01%

### CER by Pipeline and Engine (lower is better)

| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |
|----------|-----------|--------------|---------------|
| original | 0.919 | 0.061 | 0.294 |
| pipeline_A | 0.939 | 0.057 | 0.301 |
| pipeline_B | 0.318 | 0.070 | 0.302 |
| pipeline_C | 0.351 | 0.084 | 0.315 |
| pipeline_D | 0.907 | 0.054 | 0.324 |
| pipeline_E | 0.939 | 0.057 | 0.301 |
| pipeline_F | 0.231 | 0.091 | 0.297 |

### Processing Time per Page (seconds)

| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |
|----------|------------|-----------|--------------|--------------|-------|
| original | 0.0 | 0.4 | 3.64 | 2.65 | 6.7 |
| pipeline_A | 0.12 | 0.41 | 3.37 | 2.11 | 6.0 |
| pipeline_B | 0.59 | 0.96 | 3.95 | 3.36 | 8.9 |
| pipeline_C | 0.4 | 1.52 | 4.24 | 3.62 | 9.8 |
| pipeline_D | 0.04 | 0.45 | 3.88 | 3.46 | 7.8 |
| pipeline_E | 0.15 | 0.43 | 4.61 | 3.55 | 8.7 |
| pipeline_F | 0.62 | 1.15 | 4.0 | 3.85 | 9.6 |

### Key Field Recognition (best pipeline per engine)

| Engine | Best pipeline | Invoice # found | Amount found | Currency |
|--------|--------------|-----------------|--------------|----------|
| tesseract | pipeline_F | ocT26000086 | 4,200.00 | — |
| paddleocr_en | pipeline_D | OCT26000082 | 4,200.00 | — |
| paddleocr_ar | original | OCT26000090 | 200.00 | — |

## inv_02_arabic_scanned_A.pdf
Tags: `arabic, scanned`  |  AlSaif invoice A  |  1659×2353 px

Line coverage: H=0.11%  V=0.73%  Total=0.84%

### CER by Pipeline and Engine (lower is better)

| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |
|----------|-----------|--------------|---------------|
| original | 0.000 | 0.871 | 0.838 |
| pipeline_A | 0.773 | 0.884 | 0.834 |
| pipeline_B | 0.623 | 0.834 | 0.820 |
| pipeline_C | 0.746 | 0.869 | 0.846 |
| pipeline_D | 0.660 | 0.838 | 0.808 |
| pipeline_E | 0.773 | 0.884 | 0.834 |
| pipeline_F | 0.733 | 0.848 | 0.850 |

### Processing Time per Page (seconds)

| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |
|----------|------------|-----------|--------------|--------------|-------|
| original | 0.0 | 1.45 | 3.84 | 1.7 | 7.0 |
| pipeline_A | 0.15 | 2.18 | 3.13 | 1.53 | 7.0 |
| pipeline_B | 0.94 | 1.2 | 3.7 | 1.66 | 7.5 |
| pipeline_C | 0.32 | 0.68 | 3.27 | 1.91 | 6.2 |
| pipeline_D | 0.06 | 0.85 | 3.28 | 1.45 | 5.6 |
| pipeline_E | 0.17 | 1.66 | 3.77 | 1.33 | 6.9 |
| pipeline_F | 0.66 | 0.64 | 2.99 | 1.44 | 5.7 |

### Key Field Recognition (best pipeline per engine)

| Engine | Best pipeline | Invoice # found | Amount found | Currency |
|--------|--------------|-----------------|--------------|----------|
| tesseract | original | — | — | — |
| paddleocr_en | pipeline_B | — | — | — |
| paddleocr_ar | pipeline_D | — | — | — |

## inv_03_arabic_scanned_B.pdf
Tags: `arabic, scanned`  |  AlSaif invoice B  |  1662×2359 px

Line coverage: H=0.08%  V=0.38%  Total=0.46%

### CER by Pipeline and Engine (lower is better)

| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |
|----------|-----------|--------------|---------------|
| original | 0.000 | 0.844 | 0.838 |
| pipeline_A | 1.071 | 0.858 | 0.810 |
| pipeline_B | 0.663 | 0.818 | 0.822 |
| pipeline_C | 0.680 | 0.845 | 0.839 |
| pipeline_D | 0.654 | 0.836 | 0.794 |
| pipeline_E | 1.071 | 0.858 | 0.810 |
| pipeline_F | 0.668 | 0.833 | 0.827 |

### Processing Time per Page (seconds)

| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |
|----------|------------|-----------|--------------|--------------|-------|
| original | 0.0 | 1.27 | 2.91 | 1.51 | 5.7 |
| pipeline_A | 0.14 | 1.66 | 3.85 | 1.74 | 7.4 |
| pipeline_B | 0.61 | 1.06 | 3.23 | 1.24 | 6.1 |
| pipeline_C | 0.29 | 0.8 | 2.77 | 1.25 | 5.1 |
| pipeline_D | 0.05 | 0.91 | 3.06 | 1.8 | 5.8 |
| pipeline_E | 0.16 | 1.59 | 3.12 | 1.64 | 6.5 |
| pipeline_F | 0.7 | 0.94 | 3.1 | 1.78 | 6.5 |

### Key Field Recognition (best pipeline per engine)

| Engine | Best pipeline | Invoice # found | Amount found | Currency |
|--------|--------------|-----------------|--------------|----------|
| tesseract | original | — | — | — |
| paddleocr_en | pipeline_B | — | — | — |
| paddleocr_ar | pipeline_D | — | — | — |

## inv_04_arabic_scanned_C.pdf
Tags: `arabic, scanned`  |  AlSaif invoice C  |  1659×2359 px

Line coverage: H=0.13%  V=0.83%  Total=0.96%

### CER by Pipeline and Engine (lower is better)

| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |
|----------|-----------|--------------|---------------|
| original | 0.000 | 0.871 | 0.863 |
| pipeline_A | 0.699 | 0.876 | 0.849 |
| pipeline_B | 0.653 | 0.849 | 0.838 |
| pipeline_C | 0.692 | 0.855 | 0.846 |
| pipeline_D | 0.669 | 0.855 | 0.815 |
| pipeline_E | 0.699 | 0.876 | 0.849 |
| pipeline_F | 0.747 | 0.853 | 0.829 |

### Processing Time per Page (seconds)

| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |
|----------|------------|-----------|--------------|--------------|-------|
| original | 0.0 | 1.3 | 3.21 | 1.63 | 6.1 |
| pipeline_A | 0.24 | 1.33 | 3.21 | 1.48 | 6.3 |
| pipeline_B | 0.64 | 1.06 | 3.08 | 1.99 | 6.8 |
| pipeline_C | 0.44 | 1.31 | 3.97 | 1.43 | 7.2 |
| pipeline_D | 0.06 | 0.89 | 2.86 | 1.55 | 5.4 |
| pipeline_E | 0.16 | 1.32 | 3.35 | 2.12 | 7.0 |
| pipeline_F | 0.82 | 0.7 | 3.46 | 1.94 | 6.9 |

### Key Field Recognition (best pipeline per engine)

| Engine | Best pipeline | Invoice # found | Amount found | Currency |
|--------|--------------|-----------------|--------------|----------|
| tesseract | original | — | — | — |
| paddleocr_en | pipeline_B | — | — | — |
| paddleocr_ar | pipeline_D | — | — | — |

## inv_05_arabic_scanned_D.pdf
Tags: `arabic, scanned`  |  AlSaif invoice D  |  1656×2356 px

Line coverage: H=0.12%  V=0.69%  Total=0.81%

### CER by Pipeline and Engine (lower is better)

| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |
|----------|-----------|--------------|---------------|
| original | 0.000 | 0.838 | 0.841 |
| pipeline_A | 0.831 | 0.831 | 0.895 |
| pipeline_B | 0.659 | 0.840 | 0.837 |
| pipeline_C | 0.658 | 0.826 | 0.837 |
| pipeline_D | 0.670 | 0.862 | 0.852 |
| pipeline_E | 0.831 | 0.831 | 0.895 |
| pipeline_F | 0.684 | 0.821 | 0.831 |

### Processing Time per Page (seconds)

| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |
|----------|------------|-----------|--------------|--------------|-------|
| original | 0.0 | 1.11 | 3.7 | 1.32 | 6.1 |
| pipeline_A | 0.13 | 1.41 | 3.12 | 1.6 | 6.3 |
| pipeline_B | 0.62 | 0.83 | 3.37 | 2.46 | 7.3 |
| pipeline_C | 0.38 | 0.88 | 3.01 | 1.71 | 6.0 |
| pipeline_D | 0.05 | 1.2 | 3.02 | 1.55 | 5.8 |
| pipeline_E | 0.19 | 1.47 | 3.21 | 1.61 | 6.5 |
| pipeline_F | 0.62 | 0.86 | 3.07 | 1.36 | 5.9 |

### Key Field Recognition (best pipeline per engine)

| Engine | Best pipeline | Invoice # found | Amount found | Currency |
|--------|--------------|-----------------|--------------|----------|
| tesseract | original | — | — | — |
| paddleocr_en | pipeline_F | OCT26000096 | 4,830.00 | — |
| paddleocr_ar | pipeline_F | — | — | — |

## inv_06_arabic_scanned_E.pdf
Tags: `arabic, scanned`  |  AlSaif invoice E  |  1659×2353 px

Line coverage: H=0.07%  V=0.54%  Total=0.61%

### CER by Pipeline and Engine (lower is better)

| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |
|----------|-----------|--------------|---------------|
| original | 0.000 | 0.867 | 0.830 |
| pipeline_A | 0.728 | 0.870 | 0.802 |
| pipeline_B | 0.665 | 0.870 | 0.817 |
| pipeline_C | 0.642 | 0.858 | 0.806 |
| pipeline_D | 0.680 | 0.853 | 0.809 |
| pipeline_E | 0.728 | 0.870 | 0.802 |
| pipeline_F | 0.704 | 0.874 | 0.823 |

### Processing Time per Page (seconds)

| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |
|----------|------------|-----------|--------------|--------------|-------|
| original | 0.0 | 1.26 | 3.02 | 1.67 | 6.0 |
| pipeline_A | 0.12 | 1.41 | 2.72 | 2.02 | 6.3 |
| pipeline_B | 0.61 | 1.05 | 2.98 | 1.84 | 6.5 |
| pipeline_C | 0.3 | 1.47 | 3.44 | 1.62 | 6.8 |
| pipeline_D | 0.06 | 0.81 | 2.79 | 1.92 | 5.6 |
| pipeline_E | 0.21 | 1.41 | 2.86 | 1.89 | 6.4 |
| pipeline_F | 0.71 | 1.25 | 4.17 | 1.68 | 7.8 |

### Key Field Recognition (best pipeline per engine)

| Engine | Best pipeline | Invoice # found | Amount found | Currency |
|--------|--------------|-----------------|--------------|----------|
| tesseract | original | — | — | — |
| paddleocr_en | pipeline_D | — | — | — |
| paddleocr_ar | pipeline_A | — | — | — |

## inv_07_mixed_scanned.pdf
Tags: `arabic, mixed, scanned`  |  SAIFM mixed invoice  |  1662×2359 px

Line coverage: H=0.15%  V=0.52%  Total=0.67%

### CER by Pipeline and Engine (lower is better)

| Pipeline | Tesseract | PaddleOCR en | PaddleOCR ar |
|----------|-----------|--------------|---------------|
| original | 3.801 | 2.794 | 1.134 |
| pipeline_A | 3.437 | 3.094 | 0.960 |
| pipeline_B | 2.744 | 3.614 | 1.065 |
| pipeline_C | 1.451 | 3.379 | 1.058 |
| pipeline_D | 1.852 | 3.603 | 1.054 |
| pipeline_E | 3.437 | 3.094 | 0.960 |
| pipeline_F | 1.426 | 3.209 | 0.841 |

### Processing Time per Page (seconds)

| Pipeline | Preprocess | Tesseract | PaddleOCR en | PaddleOCR ar | Total |
|----------|------------|-----------|--------------|--------------|-------|
| original | 0.0 | 2.15 | 3.4 | 1.11 | 6.7 |
| pipeline_A | 0.18 | 1.82 | 2.91 | 1.1 | 6.0 |
| pipeline_B | 0.69 | 1.47 | 2.86 | 1.23 | 6.2 |
| pipeline_C | 0.31 | 0.92 | 3.01 | 1.43 | 5.7 |
| pipeline_D | 0.05 | 1.06 | 2.87 | 1.07 | 5.1 |
| pipeline_E | 0.17 | 1.95 | 3.18 | 1.11 | 6.4 |
| pipeline_F | 0.71 | 0.88 | 2.91 | 1.03 | 5.5 |

### Key Field Recognition (best pipeline per engine)

| Engine | Best pipeline | Invoice # found | Amount found | Currency |
|--------|--------------|-----------------|--------------|----------|
| tesseract | pipeline_F | — | — | — |
| paddleocr_en | original | — | 0.00 | SAR |
| paddleocr_ar | pipeline_F | — | — | — |

