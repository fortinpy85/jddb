# backend/src/jd_ingestion/api/metadata.py

API_TITLE = "JDDB - Government Job Description Database"
API_DESCRIPTION = """
## Government Job Description Management System

A comprehensive API for processing, managing, and searching government job description files.
Built for the Government of Canada to modernize job description workflows.

### Key Features
- **File Processing**: Support for .txt, .doc, .docx, and .pdf formats
- **Semantic Search**: AI-powered search with pgvector and OpenAI embeddings
- **Bilingual Support**: Full English/French language support
- **Content Analysis**: Automated parsing of job sections and metadata
- **Quality Assurance**: Built-in validation and quality checks
- **Analytics**: Comprehensive usage tracking and analytics

### API Documentation
- **Interactive Docs**: Available at `/api/docs`
- **OpenAPI Schema**: Available at `/api/openapi.json`
- **Health Check**: Available at `/health`

### Authentication
Currently operating in development mode. Production deployment will include
appropriate government authentication mechanisms.

### Support
For issues and support, visit: https://github.com/fortinpy85/jddb/issues
"""
API_VERSION = "1.0.0"
API_CONTACT = {
    "name": "JDDB Development Team",
    "url": "https://github.com/fortinpy85/jddb",
    "email": "support@jddb.gov.ca",
}
API_LICENSE_INFO = {
    "name": "MIT License",
    "url": "https://github.com/fortinpy85/jddb/blob/main/LICENSE",
}
API_SERVERS = [
    {"url": "http://localhost:8000", "description": "Development server"},
    {
        "url": "https://api.jddb.gov.ca",
        "description": "Production server (placeholder)",
    },
]
