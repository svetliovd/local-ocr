# local-ocr

This project is OCR reader and file converter. It serves the following purposes:
1. It runs locally, on a home server, WLS Ubuntu 24.04. When it is run, it serves localhost:8501 in a browser. If a domain name is added, the server has a static IP so it can be accesses through https webpage.
2. The application accepts scanned or photographed PNG images, which have to named 0001.png, 0002.png, ... and so on up to the last page. It can read as many files, as needed. The files have to be archived in a .zip files and uploaded.
3. When uploaded, the user has several options to attend:
- Number of CPU cores - depends of the server's CPU, currently supports between 1 and 12. More core, faster work, but only if the server is capable.
- Type of converstion - the application can generate either searchable PDF (you can mark and copy-paste the text), raw-pdf or editable .docx text document. The quality of the conversion relies on the quality of the scanned images.
- The user has the option to select Math - optimizes the application to try and recognise mathematics formulas and figures.
- The supported languages are Bulgarian, Romanian and English. Tha main goal of this application is to provide serachable text documents for Google's notebookLM platform. It was tested with a Romainian-Bulgarian language dictionary. The idea behind the project was, that the local-ocr application has to convert a textbook dictionary into digital text file, which will help NotebookLM to translate math problems from Bulgarian to Romainian language and vice-versa.

NotebookLM link:

**https://notebooklm.google.com/notebook/83fe6406-ae5f-4662-bfc3-8a53408412ad**

To run the application in WSL (Ubuntu), use one command:

```bash
bash run_app.sh
```

This script automatically:
- creates `.venv` (if it does not exist),
- activates the environment,
- installs `requirements.txt`,
- makes `ocr_pipeline.sh` executable,
- starts Streamlit.

Access the application by opening a browser and write in the address bar: localhost:8501
