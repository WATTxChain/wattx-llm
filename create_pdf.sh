#!/bin/bash
# WATTxLLM PDF Generator
# Converts markdown documentation to PDF

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="$SCRIPT_DIR/pdf_output"

echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║           WATTxLLM PDF Documentation Generator                 ║"
echo "╚═══════════════════════════════════════════════════════════════╝"

# Check for pandoc
if ! command -v pandoc &> /dev/null; then
    echo "Installing pandoc..."
    sudo apt update
    sudo apt install -y pandoc texlive-latex-base texlive-fonts-recommended \
        texlive-latex-extra texlive-xetex
fi

# Check for wkhtmltopdf (alternative)
if ! command -v wkhtmltopdf &> /dev/null; then
    echo "Installing wkhtmltopdf..."
    sudo apt install -y wkhtmltopdf
fi

# Create output directory
mkdir -p "$OUTPUT_DIR"

echo ""
echo "Generating PDFs..."
echo ""

# Method 1: Using Pandoc with LaTeX
generate_with_pandoc() {
    local input="$1"
    local output="$2"
    local title="$3"

    echo "  Generating: $output (pandoc)"

    pandoc "$input" \
        -o "$output" \
        --pdf-engine=xelatex \
        -V geometry:margin=1in \
        -V documentclass=report \
        -V title="$title" \
        -V author="WATTxLLM Project" \
        -V date="$(date +%Y-%m-%d)" \
        --toc \
        --toc-depth=3 \
        --highlight-style=tango \
        -V colorlinks=true \
        -V linkcolor=blue \
        -V urlcolor=blue \
        2>/dev/null || return 1

    return 0
}

# Method 2: Using wkhtmltopdf (HTML intermediary)
generate_with_wkhtmltopdf() {
    local input="$1"
    local output="$2"
    local title="$3"

    echo "  Generating: $output (wkhtmltopdf)"

    # Convert MD to HTML first
    local html_temp=$(mktemp --suffix=.html)

    # Create styled HTML
    cat > "$html_temp" << 'HTMLHEAD'
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            line-height: 1.6;
            max-width: 900px;
            margin: 0 auto;
            padding: 20px;
            color: #333;
        }
        h1 { color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }
        h2 { color: #34495e; border-bottom: 1px solid #bdc3c7; padding-bottom: 5px; }
        h3 { color: #7f8c8d; }
        code {
            background: #f4f4f4;
            padding: 2px 6px;
            border-radius: 3px;
            font-family: 'Consolas', 'Monaco', monospace;
        }
        pre {
            background: #2d2d2d;
            color: #f8f8f2;
            padding: 15px;
            border-radius: 5px;
            overflow-x: auto;
            font-size: 12px;
        }
        pre code {
            background: none;
            padding: 0;
            color: inherit;
        }
        table {
            border-collapse: collapse;
            width: 100%;
            margin: 20px 0;
        }
        th, td {
            border: 1px solid #ddd;
            padding: 12px;
            text-align: left;
        }
        th { background: #3498db; color: white; }
        tr:nth-child(even) { background: #f9f9f9; }
        blockquote {
            border-left: 4px solid #3498db;
            margin: 20px 0;
            padding: 10px 20px;
            background: #f9f9f9;
        }
        .page-break { page-break-after: always; }
    </style>
</head>
<body>
HTMLHEAD

    # Convert markdown to HTML and append
    pandoc "$input" -t html >> "$html_temp" 2>/dev/null || {
        # Fallback: simple conversion
        cat "$input" >> "$html_temp"
    }

    echo "</body></html>" >> "$html_temp"

    # Convert to PDF
    wkhtmltopdf \
        --enable-local-file-access \
        --page-size Letter \
        --margin-top 20mm \
        --margin-bottom 20mm \
        --margin-left 15mm \
        --margin-right 15mm \
        --header-center "$title" \
        --header-font-size 9 \
        --header-spacing 5 \
        --footer-center "Page [page] of [topage]" \
        --footer-font-size 9 \
        --footer-spacing 5 \
        "$html_temp" "$output" 2>/dev/null

    rm -f "$html_temp"
}

# Generate PDFs for each document
documents=(
    "WATTxLLM_COMPLETE_GUIDE.md|WATTxLLM_Complete_Guide.pdf|WATTxLLM Complete Technical Guide"
    "GENESIS_COGNITIVE_CORE.md|WATTxLLM_Cognitive_Core.pdf|WATTxLLM Cognitive Core Specification"
    "GENESIS_EXECUTION_PLAN_v2.md|WATTxLLM_Execution_Plan.pdf|WATTxLLM Execution Plan"
    "GENESIS_ORACLE_VM_PROTOCOL.md|WATTxLLM_Oracle_VM_Protocol.pdf|WATTxLLM Oracle VM Protocol"
    "BOOTSTRAP_SINGLE_NODE.md|WATTxLLM_Bootstrap_Guide.pdf|WATTxLLM Single Node Bootstrap"
    "VISION_DRAFT_FOR_REVIEW.md|WATTxLLM_Vision.pdf|WATTxLLM Vision Document"
)

success_count=0
fail_count=0

for doc in "${documents[@]}"; do
    IFS='|' read -r input output title <<< "$doc"

    if [ -f "$SCRIPT_DIR/$input" ]; then
        # Try pandoc first, fall back to wkhtmltopdf
        if generate_with_pandoc "$SCRIPT_DIR/$input" "$OUTPUT_DIR/$output" "$title"; then
            ((success_count++))
            echo "    ✓ Success: $output"
        elif generate_with_wkhtmltopdf "$SCRIPT_DIR/$input" "$OUTPUT_DIR/$output" "$title"; then
            ((success_count++))
            echo "    ✓ Success: $output (fallback method)"
        else
            ((fail_count++))
            echo "    ✗ Failed: $output"
        fi
    else
        echo "  Skipping: $input (not found)"
    fi
done

echo ""
echo "════════════════════════════════════════════════════════════════"
echo "PDF Generation Complete!"
echo ""
echo "  Successful: $success_count"
echo "  Failed:     $fail_count"
echo ""
echo "  Output directory: $OUTPUT_DIR"
echo ""
ls -la "$OUTPUT_DIR"/*.pdf 2>/dev/null || echo "  No PDFs generated"
echo "════════════════════════════════════════════════════════════════"

# Create combined PDF
if [ $success_count -gt 0 ]; then
    echo ""
    echo "Creating combined PDF..."

    if command -v pdfunite &> /dev/null; then
        pdfunite "$OUTPUT_DIR"/*.pdf "$OUTPUT_DIR/WATTxLLM_Complete_Documentation.pdf" 2>/dev/null && \
            echo "  Combined PDF: $OUTPUT_DIR/WATTxLLM_Complete_Documentation.pdf"
    elif command -v pdftk &> /dev/null; then
        pdftk "$OUTPUT_DIR"/*.pdf cat output "$OUTPUT_DIR/WATTxLLM_Complete_Documentation.pdf" && \
            echo "  Combined PDF: $OUTPUT_DIR/WATTxLLM_Complete_Documentation.pdf"
    else
        echo "  (Install poppler-utils or pdftk to create combined PDF)"
    fi
fi

echo ""
echo "Done!"
