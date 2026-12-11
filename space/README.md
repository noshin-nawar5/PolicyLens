# PolicyLens demo app

A small web page for trying PolicyLens: paste or pick a security policy and some requirements, and see
covered / partial / gap from two methods side by side. It is a review aid, not an audit.

Code, results and limits: https://github.com/noshin-nawar5/PolicyLens

The trained model is downloaded at start-up from https://huggingface.co/noshin-nawar/policylens-classifier.
PCI DSS text is copyrighted and not included. OWASP Top 10:2025 is by the OWASP Foundation, CC BY 3.0.

Run it yourself from the repo root:

    pip install -e ".[ml,app]"
    streamlit run space/app.py
