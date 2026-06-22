"""Start the MindSpider web application (Flask server)."""
from .app import create_app

app = create_app()

if __name__ == "__main__":
    print("=" * 50)
    print("  MindSpider Web App")
    print("  http://localhost:8080")
    print("=" * 50)
    app.run(host="0.0.0.0", port=8080, debug=False)
