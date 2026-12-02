import os
import sqlite3
import pandas as pd
from flask import Flask, jsonify, request, abort

app = Flask(__name__)

bw_final_db = os.path.join("data", "bookworld_final.db")
token = "motdepasse"

@app.before_request
def check_key():
	if request.path == "/health":
		return
	if request.headers.get("x-token") != token:
		abort(401)

@app.route("/health", methods=["GET"])
def health():
	return jsonify({"status":"ok"})


@app.route("/sales-by-country",methods=["GET"])
def sales_by_country():
	conn = sqlite3.connect(bw_final_db)
	df = pd.read_sql("select * from sales_by_country", conn)
	conn.close()

	return jsonify(df.to_dict(orient="records"))

if __name__ == "__main__":
	app.run(debug= True)
