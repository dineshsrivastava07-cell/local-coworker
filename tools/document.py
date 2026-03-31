"""
Tools Layer - Document Generation Tool
Provides document creation capabilities (Excel, Word, PowerPoint, PDF).
"""
import asyncio
import logging
import json
from typing import Optional, Any
from pathlib import Path
from datetime import datetime

from core.models import ActionCategory
from tools.base import BaseTool, ToolResult

logger = logging.getLogger(__name__)


class DocumentTool(BaseTool):
    """
    Tool for creating and manipulating documents.
    Supports Excel, Word, PowerPoint, and PDF generation.
    """
    
    name = "document"
    description = "Create and manipulate documents (Excel, Word, PowerPoint, PDF)"
    
    def __init__(self, output_dir: str = "~/.local-coworker/documents"):
        """
        Initialize the document tool.
        
        Args:
            output_dir: Directory for created documents
        """
        super().__init__()
        self.output_dir = Path(output_dir).expanduser()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Register actions
        self.register_action("create_excel", self.create_excel)
        self.register_action("create_word", self.create_word)
        self.register_action("create_pptx", self.create_pptx)
        self.register_action("create_pdf", self.create_pdf)
        self.register_action("create_csv", self.create_csv)
        self.register_action("create_json", self.create_json)
        self.register_action("create_markdown", self.create_markdown)
    
    def get_action_category(self, action: str, params: dict) -> ActionCategory:
        """Get the category for an action."""
        # Document creation is safe by default
        return ActionCategory.SAFE
    
    def _generate_filename(self, prefix: str, extension: str) -> str:
        """Generate a unique filename."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{timestamp}.{extension}"
    
    async def create_excel(
        self,
        data: list[dict] | list[list],
        filename: Optional[str] = None,
        sheet_name: str = "Sheet1",
        headers: Optional[list[str]] = None,
        title: Optional[str] = None
    ) -> ToolResult:
        """
        Create an Excel file.
        
        Args:
            data: Data as list of dicts or list of lists
            filename: Output filename (auto-generated if not provided)
            sheet_name: Name of the worksheet
            headers: Column headers (inferred from data if not provided)
            title: Optional title row
            
        Returns:
            ToolResult with file path
        """
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment, PatternFill
            from openpyxl.utils import get_column_letter
        except ImportError:
            return ToolResult(
                success=False,
                error="openpyxl not installed. Run: pip install openpyxl"
            )
        
        try:
            # Generate filename
            if filename is None:
                filename = self._generate_filename("workbook", "xlsx")
            elif not filename.endswith(".xlsx"):
                filename += ".xlsx"
            
            filepath = self.output_dir / filename
            
            # Create workbook
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = sheet_name
            
            row_offset = 1
            
            # Add title if provided
            if title:
                ws.cell(row=1, column=1, value=title)
                ws.cell(row=1, column=1).font = Font(bold=True, size=14)
                row_offset = 3
            
            # Determine headers
            if headers is None and data:
                if isinstance(data[0], dict):
                    headers = list(data[0].keys())
                else:
                    headers = [f"Column {i+1}" for i in range(len(data[0]))]
            
            # Write headers
            if headers:
                for col, header in enumerate(headers, 1):
                    cell = ws.cell(row=row_offset, column=col, value=header)
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill(start_color="DAEEF3", end_color="DAEEF3", fill_type="solid")
                row_offset += 1
            
            # Write data
            for row_idx, row_data in enumerate(data, row_offset):
                if isinstance(row_data, dict):
                    for col, header in enumerate(headers, 1):
                        ws.cell(row=row_idx, column=col, value=row_data.get(header, ""))
                else:
                    for col, value in enumerate(row_data, 1):
                        ws.cell(row=row_idx, column=col, value=value)
            
            # Auto-adjust column widths
            for col in range(1, len(headers or []) + 1):
                max_length = 0
                column_letter = get_column_letter(col)
                for row in ws.iter_rows(min_col=col, max_col=col):
                    for cell in row:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                ws.column_dimensions[column_letter].width = min(max_length + 2, 50)
            
            # Save
            wb.save(str(filepath))
            
            return ToolResult(
                success=True,
                output=f"Excel file created: {filepath}",
                metadata={
                    "filepath": str(filepath),
                    "filename": filename,
                    "rows": len(data),
                    "columns": len(headers or [])
                }
            )
            
        except Exception as e:
            logger.error(f"Excel creation error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def create_word(
        self,
        content: str,
        filename: Optional[str] = None,
        title: Optional[str] = None,
        author: Optional[str] = None,
        sections: Optional[list[dict]] = None
    ) -> ToolResult:
        """
        Create a Word document.
        
        Args:
            content: Main content (can include markdown-style formatting)
            filename: Output filename
            title: Document title
            author: Document author
            sections: Optional structured sections [{heading, content, level}]
            
        Returns:
            ToolResult with file path
        """
        try:
            from docx import Document
            from docx.shared import Inches, Pt
            from docx.enum.text import WD_ALIGN_PARAGRAPH
        except ImportError:
            return ToolResult(
                success=False,
                error="python-docx not installed. Run: pip install python-docx"
            )
        
        try:
            if filename is None:
                filename = self._generate_filename("document", "docx")
            elif not filename.endswith(".docx"):
                filename += ".docx"
            
            filepath = self.output_dir / filename
            
            doc = Document()
            
            # Set document properties
            if author:
                doc.core_properties.author = author
            if title:
                doc.core_properties.title = title
            
            # Add title
            if title:
                heading = doc.add_heading(title, 0)
                heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
            
            # Add sections if provided
            if sections:
                for section in sections:
                    level = section.get("level", 1)
                    heading_text = section.get("heading", "")
                    section_content = section.get("content", "")
                    
                    if heading_text:
                        doc.add_heading(heading_text, level)
                    
                    if section_content:
                        doc.add_paragraph(section_content)
            
            # Add main content
            elif content:
                # Simple markdown-like parsing
                lines = content.split("\n")
                for line in lines:
                    if line.startswith("# "):
                        doc.add_heading(line[2:], 1)
                    elif line.startswith("## "):
                        doc.add_heading(line[3:], 2)
                    elif line.startswith("### "):
                        doc.add_heading(line[4:], 3)
                    elif line.startswith("- ") or line.startswith("* "):
                        p = doc.add_paragraph(line[2:], style="List Bullet")
                    elif line.strip():
                        doc.add_paragraph(line)
            
            # Save
            doc.save(str(filepath))
            
            return ToolResult(
                success=True,
                output=f"Word document created: {filepath}",
                metadata={
                    "filepath": str(filepath),
                    "filename": filename,
                    "title": title
                }
            )
            
        except Exception as e:
            logger.error(f"Word creation error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def create_pptx(
        self,
        slides: list[dict],
        filename: Optional[str] = None,
        title: Optional[str] = None,
        subtitle: Optional[str] = None
    ) -> ToolResult:
        """
        Create a PowerPoint presentation.
        
        Args:
            slides: List of slide definitions [{title, content, bullet_points, layout}]
            filename: Output filename
            title: Presentation title (first slide)
            subtitle: Subtitle for title slide
            
        Returns:
            ToolResult with file path
        """
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
        except ImportError:
            return ToolResult(
                success=False,
                error="python-pptx not installed. Run: pip install python-pptx"
            )
        
        try:
            if filename is None:
                filename = self._generate_filename("presentation", "pptx")
            elif not filename.endswith(".pptx"):
                filename += ".pptx"
            
            filepath = self.output_dir / filename
            
            prs = Presentation()
            
            # Add title slide if provided
            if title:
                title_slide_layout = prs.slide_layouts[0]  # Title slide
                slide = prs.slides.add_slide(title_slide_layout)
                slide.shapes.title.text = title
                if subtitle:
                    slide.placeholders[1].text = subtitle
            
            # Add content slides
            for slide_def in slides:
                slide_title = slide_def.get("title", "")
                content = slide_def.get("content", "")
                bullet_points = slide_def.get("bullet_points", [])
                layout = slide_def.get("layout", "bullet")
                
                if layout == "title_only":
                    slide_layout = prs.slide_layouts[5]  # Blank
                elif layout == "two_column":
                    slide_layout = prs.slide_layouts[3]  # Two content
                else:
                    slide_layout = prs.slide_layouts[1]  # Title and content
                
                slide = prs.slides.add_slide(slide_layout)
                
                # Set title
                if slide.shapes.title and slide_title:
                    slide.shapes.title.text = slide_title
                
                # Add content
                if bullet_points and len(slide.placeholders) > 1:
                    body_shape = slide.placeholders[1]
                    tf = body_shape.text_frame
                    
                    for i, point in enumerate(bullet_points):
                        if i == 0:
                            tf.text = point
                        else:
                            p = tf.add_paragraph()
                            p.text = point
                            p.level = 0
                
                elif content and len(slide.placeholders) > 1:
                    body_shape = slide.placeholders[1]
                    body_shape.text_frame.text = content
            
            # Save
            prs.save(str(filepath))
            
            return ToolResult(
                success=True,
                output=f"PowerPoint created: {filepath}",
                metadata={
                    "filepath": str(filepath),
                    "filename": filename,
                    "slides": len(slides) + (1 if title else 0)
                }
            )
            
        except Exception as e:
            logger.error(f"PowerPoint creation error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def create_pdf(
        self,
        content: str,
        filename: Optional[str] = None,
        title: Optional[str] = None
    ) -> ToolResult:
        """
        Create a simple PDF document.
        
        Args:
            content: Text content
            filename: Output filename
            title: Document title
            
        Returns:
            ToolResult with file path
        """
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.pdfgen import canvas
            from reportlab.lib.units import inch
        except ImportError:
            return ToolResult(
                success=False,
                error="reportlab not installed. Run: pip install reportlab"
            )
        
        try:
            if filename is None:
                filename = self._generate_filename("document", "pdf")
            elif not filename.endswith(".pdf"):
                filename += ".pdf"
            
            filepath = self.output_dir / filename
            
            c = canvas.Canvas(str(filepath), pagesize=letter)
            width, height = letter
            
            y = height - inch
            
            # Add title
            if title:
                c.setFont("Helvetica-Bold", 16)
                c.drawString(inch, y, title)
                y -= 30
            
            # Add content
            c.setFont("Helvetica", 12)
            lines = content.split("\n")
            
            for line in lines:
                if y < inch:
                    c.showPage()
                    y = height - inch
                    c.setFont("Helvetica", 12)
                
                c.drawString(inch, y, line[:80])  # Truncate long lines
                y -= 15
            
            c.save()
            
            return ToolResult(
                success=True,
                output=f"PDF created: {filepath}",
                metadata={
                    "filepath": str(filepath),
                    "filename": filename
                }
            )
            
        except Exception as e:
            logger.error(f"PDF creation error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def create_csv(
        self,
        data: list[dict] | list[list],
        filename: Optional[str] = None,
        headers: Optional[list[str]] = None
    ) -> ToolResult:
        """
        Create a CSV file.
        
        Args:
            data: Data as list of dicts or list of lists
            filename: Output filename
            headers: Column headers
            
        Returns:
            ToolResult with file path
        """
        import csv
        
        try:
            if filename is None:
                filename = self._generate_filename("data", "csv")
            elif not filename.endswith(".csv"):
                filename += ".csv"
            
            filepath = self.output_dir / filename
            
            with open(filepath, "w", newline="", encoding="utf-8") as f:
                if data and isinstance(data[0], dict):
                    headers = headers or list(data[0].keys())
                    writer = csv.DictWriter(f, fieldnames=headers)
                    writer.writeheader()
                    writer.writerows(data)
                else:
                    writer = csv.writer(f)
                    if headers:
                        writer.writerow(headers)
                    writer.writerows(data)
            
            return ToolResult(
                success=True,
                output=f"CSV created: {filepath}",
                metadata={
                    "filepath": str(filepath),
                    "filename": filename,
                    "rows": len(data)
                }
            )
            
        except Exception as e:
            logger.error(f"CSV creation error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def create_json(
        self,
        data: Any,
        filename: Optional[str] = None,
        indent: int = 2
    ) -> ToolResult:
        """
        Create a JSON file.
        
        Args:
            data: Data to serialize
            filename: Output filename
            indent: Indentation level
            
        Returns:
            ToolResult with file path
        """
        try:
            if filename is None:
                filename = self._generate_filename("data", "json")
            elif not filename.endswith(".json"):
                filename += ".json"
            
            filepath = self.output_dir / filename
            
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
            
            return ToolResult(
                success=True,
                output=f"JSON created: {filepath}",
                metadata={
                    "filepath": str(filepath),
                    "filename": filename
                }
            )
            
        except Exception as e:
            logger.error(f"JSON creation error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def create_markdown(
        self,
        content: str,
        filename: Optional[str] = None,
        title: Optional[str] = None
    ) -> ToolResult:
        """
        Create a Markdown file.
        
        Args:
            content: Markdown content
            filename: Output filename
            title: Document title (added as H1)
            
        Returns:
            ToolResult with file path
        """
        try:
            if filename is None:
                filename = self._generate_filename("document", "md")
            elif not filename.endswith(".md"):
                filename += ".md"
            
            filepath = self.output_dir / filename
            
            with open(filepath, "w", encoding="utf-8") as f:
                if title:
                    f.write(f"# {title}\n\n")
                f.write(content)
            
            return ToolResult(
                success=True,
                output=f"Markdown created: {filepath}",
                metadata={
                    "filepath": str(filepath),
                    "filename": filename
                }
            )
            
        except Exception as e:
            logger.error(f"Markdown creation error: {e}")
            return ToolResult(success=False, error=str(e))
