"""
==============================================================================
Sales Forecasting System - Machine Learning Web Application
Backend: Flask, Pandas, NumPy, Scikit-learn
Model: Pre-trained Random Forest Regression
==============================================================================
"""

import os
import io
import csv
import pickle
import logging
from datetime import datetime

import pandas as pd
import numpy as np
from flask import Flask, render_template, request, jsonify, Response, redirect, url_for

# ----------------------------------------------------------------------------
# Application Setup & Logging Configuration
# ----------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Base directories
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "model", "sales_forecasting_model.pkl")
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "sales.csv")

# Exact Model Features (DO NOT ALTER ORDER OR NAMES)
MODEL_FEATURES = ["Year", "Month", "Quarter", "Lag_1", "Lag_2", "Lag_3"]

# ----------------------------------------------------------------------------
# Model Evaluation Metrics Configuration (from Google Colab evaluation)
# ----------------------------------------------------------------------------
MODEL_METRICS = {
    "mae": 14694.53,       # Mean Absolute Error
    "rmse": 19587.06,      # Root Mean Squared Error
    "r2_score": 0.3959     # Coefficient of Determination (R²)
}

# ----------------------------------------------------------------------------
# Helper: Safe Model Loader
# ----------------------------------------------------------------------------
def load_forecasting_model():
    """Load the pre-trained Random Forest model from the pickle file."""
    if not os.path.exists(MODEL_PATH):
        logger.error(f"Model file not found at {MODEL_PATH}")
        return None
    try:
        with open(MODEL_PATH, "rb") as f:
            model = pickle.load(f)
        logger.info("Random Forest model successfully loaded.")
        return model
    except Exception as e:
        logger.error(f"Failed to load model: {e}")
        return None

# Load model globally on server launch
MODEL = load_forecasting_model()

# ----------------------------------------------------------------------------
# Helper: Feature Importance Extractor
# ----------------------------------------------------------------------------
def get_feature_importance(model):
    """Extract and sort feature importances from the trained model."""
    if model is None or not hasattr(model, "feature_importances_"):
        return {"features": MODEL_FEATURES, "importances": [0.0] * len(MODEL_FEATURES)}
    
    try:
        importances = model.feature_importances_
        fi_df = pd.DataFrame({
            "Feature": MODEL_FEATURES,
            "Importance": importances
        }).sort_values(by="Importance", ascending=False)

        return {
            "features": fi_df["Feature"].tolist(),
            "importances": [round(float(val), 4) for val in fi_df["Importance"].tolist()]
        }
    except Exception as e:
        logger.error(f"Error computing feature importance: {e}")
        return {"features": MODEL_FEATURES, "importances": [0.0] * len(MODEL_FEATURES)}

# ----------------------------------------------------------------------------
# Helper: Dataset Loader & Monthly Aggregator
# ----------------------------------------------------------------------------
def load_sales_dataset():
    """Load and preprocess the sales dataset, converting Order Date safely."""
    if not os.path.exists(DATASET_PATH):
        logger.warning(f"Sales dataset file not found at {DATASET_PATH}")
        return None, None

    try:
        # Try standard UTF-8 first, fallback to Latin-1
        try:
            df = pd.read_csv(DATASET_PATH, encoding="utf-8")
        except UnicodeDecodeError:
            df = pd.read_csv(DATASET_PATH, encoding="latin1")

        if df.empty:
            logger.warning("Sales dataset is empty.")
            return None, None

        # Check required columns
        if "Order Date" not in df.columns or "Sales" not in df.columns:
            logger.error("Dataset missing required 'Order Date' or 'Sales' columns.")
            return None, None

        # Safe date parsing supporting multiple formats
        df["Order Date"] = pd.to_datetime(df["Order Date"], errors="coerce")
        df["Sales"] = pd.to_numeric(df["Sales"], errors="coerce")
        df = df.dropna(subset=["Order Date", "Sales"])
        df = df.sort_values("Order Date")

        # Monthly aggregation by Start of Month (MS)
        monthly_sales = df.groupby(pd.Grouper(key="Order Date", freq="MS"))["Sales"].sum().reset_index()
        monthly_sales["Year"] = monthly_sales["Order Date"].dt.year
        monthly_sales["Month"] = monthly_sales["Order Date"].dt.month
        monthly_sales["Quarter"] = monthly_sales["Order Date"].dt.quarter

        return df, monthly_sales

    except Exception as e:
        logger.error(f"Error reading and aggregating dataset: {e}")
        return None, None

# ----------------------------------------------------------------------------
# Helper: Recursive 6-Month Forecaster
# ----------------------------------------------------------------------------
def generate_6_month_forecast(monthly_sales, model):
    """
    Recursively forecasts sales for the next 6 months using the trained model
    and latest available lag features from the historical data.
    """
    if monthly_sales is None or monthly_sales.empty or model is None:
        return []

    try:
        history = monthly_sales[["Order Date", "Sales"]].copy()
        future_forecasts = []

        for _ in range(6):
            if len(history) < 3:
                break

            # Calculate next month start date
            last_date = history["Order Date"].max()
            next_date = last_date + pd.DateOffset(months=1)

            next_year = int(next_date.year)
            next_month = int(next_date.month)
            next_quarter = int((next_month - 1) // 3 + 1)

            # Lags from the tail of history
            lag_1 = float(history["Sales"].iloc[-1])
            lag_2 = float(history["Sales"].iloc[-2])
            lag_3 = float(history["Sales"].iloc[-3])

            # Exact feature alignment
            input_df = pd.DataFrame(
                [[next_year, next_month, next_quarter, lag_1, lag_2, lag_3]],
                columns=MODEL_FEATURES
            )

            # Predict sales
            predicted_val = float(model.predict(input_df)[0])
            predicted_val = max(0.0, predicted_val)  # Floor at 0 if negative

            future_forecasts.append({
                "Date": next_date.strftime("%Y-%m-%d"),
                "Year": next_year,
                "Month": next_month,
                "Quarter": next_quarter,
                "Forecasted Sales": round(predicted_val, 2)
            })

            # Append to history for recursive multi-step forecasting
            new_row = pd.DataFrame([{"Order Date": next_date, "Sales": predicted_val}])
            history = pd.concat([history, new_row], ignore_index=True)

        return future_forecasts

    except Exception as e:
        logger.error(f"Error generating 6-month forecast: {e}")
        return []

# ----------------------------------------------------------------------------
# Helper: Compute Dashboard KPIs and Chart Payloads
# ----------------------------------------------------------------------------
def build_dashboard_context():
    """Compiles all analytics, KPIs, forecast tables, and Chart.js payloads."""
    df, monthly_sales = load_sales_dataset()
    model = MODEL or load_forecasting_model()

    # Default fallback data if dataset is not found
    kpi = {
        "total_sales": 0.0,
        "avg_monthly_sales": 0.0,
        "best_month_name": "N/A",
        "best_month_sales": 0.0,
        "total_months": 0
    }
    total_records = 0
    monthly_trend = {"dates": [], "sales": []}
    yearly_sales = {"years": [], "sales": []}
    quarterly_sales = {"quarters": [1, 2, 3, 4], "sales": [0, 0, 0, 0]}
    category_sales = {"labels": [], "sales": []}
    historical_recent = {"dates": [], "sales": []}
    latest_lags = {
        "next_year": datetime.now().year,
        "next_month": datetime.now().month,
        "next_quarter": (datetime.now().month - 1) // 3 + 1,
        "lag_1": 0.0,
        "lag_2": 0.0,
        "lag_3": 0.0
    }

    if df is not None and not df.empty and monthly_sales is not None and not monthly_sales.empty:
        total_records = len(df)
        kpi["total_sales"] = float(monthly_sales["Sales"].sum())
        kpi["avg_monthly_sales"] = float(monthly_sales["Sales"].mean())
        kpi["total_months"] = len(monthly_sales)

        # Best Month
        best_idx = monthly_sales["Sales"].idxmax()
        best_row = monthly_sales.loc[best_idx]
        kpi["best_month_name"] = best_row["Order Date"].strftime("%B %Y")
        kpi["best_month_sales"] = float(best_row["Sales"])

        # Monthly Trend
        monthly_trend["dates"] = monthly_sales["Order Date"].dt.strftime("%Y-%m").tolist()
        monthly_trend["sales"] = [round(float(s), 2) for s in monthly_sales["Sales"].tolist()]

        # Recent 12 months for dual forecast chart
        recent_tail = monthly_sales.tail(12)
        historical_recent["dates"] = recent_tail["Order Date"].dt.strftime("%Y-%m").tolist()
        historical_recent["sales"] = [round(float(s), 2) for s in recent_tail["Sales"].tolist()]

        # Yearly Sales Breakdown
        yearly_grp = df.groupby(df["Order Date"].dt.year)["Sales"].sum().reset_index()
        yearly_sales["years"] = [str(int(y)) for y in yearly_grp["Order Date"].tolist()]
        yearly_sales["sales"] = [round(float(s), 2) for s in yearly_grp["Sales"].tolist()]

        # Quarterly Breakdown
        quarter_grp = monthly_sales.groupby("Quarter")["Sales"].sum().reset_index()
        quarter_dict = dict(zip(quarter_grp["Quarter"], quarter_grp["Sales"]))
        quarterly_sales["quarters"] = [1, 2, 3, 4]
        quarterly_sales["sales"] = [round(float(quarter_dict.get(q, 0.0)), 2) for q in [1, 2, 3, 4]]

        # Category Sales (if category column exists)
        if "Category" in df.columns:
            cat_grp = df.groupby("Category")["Sales"].sum().sort_values(ascending=False).reset_index()
            category_sales["labels"] = cat_grp["Category"].tolist()
            category_sales["sales"] = [round(float(s), 2) for s in cat_grp["Sales"].tolist()]

        # Latest lags for quick predictor
        if len(monthly_sales) >= 3:
            last_date = monthly_sales["Order Date"].iloc[-1]
            next_date = last_date + pd.DateOffset(months=1)
            latest_lags["next_year"] = int(next_date.year)
            latest_lags["next_month"] = int(next_date.month)
            latest_lags["next_quarter"] = int((next_date.month - 1) // 3 + 1)
            latest_lags["lag_1"] = round(float(monthly_sales["Sales"].iloc[-1]), 2)
            latest_lags["lag_2"] = round(float(monthly_sales["Sales"].iloc[-2]), 2)
            latest_lags["lag_3"] = round(float(monthly_sales["Sales"].iloc[-3]), 2)

    # 6-Month Forecast
    forecast_list = generate_6_month_forecast(monthly_sales, model)
    feature_imp = get_feature_importance(model)

    chart_payload = {
        "monthly_trend": monthly_trend,
        "yearly_sales": yearly_sales,
        "quarterly_sales": quarterly_sales,
        "category_sales": category_sales,
        "historical_recent": historical_recent,
        "forecast_data": forecast_list,
        "feature_importance": feature_imp,
        "latest_data": latest_lags
    }

    return {
        "kpi": kpi,
        "total_records": total_records,
        "metrics": MODEL_METRICS,
        "latest_data": latest_lags,
        "forecast_table": forecast_list,
        "chart_payload": chart_payload
    }

# ----------------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------------

@app.route("/")
@app.route("/dashboard")
def dashboard():
    """Main Analytics and Sales Forecasting Dashboard."""
    context = build_dashboard_context()
    error_message = None

    if MODEL is None:
        error_message = "Random Forest model file (model/sales_forecasting_model.pkl) is not loaded."
    elif context["total_records"] == 0:
        error_message = "Sales dataset (dataset/sales.csv) was not found or could not be loaded."

    return render_template("dashboard.html", **context, error_message=error_message)


@app.route("/portal")
def portal():
    """Standalone Quick Prediction Portal."""
    context = build_dashboard_context()
    return render_template(
        "index.html",
        prediction=None,
        error=None,
        year=context["latest_data"]["next_year"],
        month=context["latest_data"]["next_month"],
        quarter=context["latest_data"]["next_quarter"],
        lag_1=context["latest_data"]["lag_1"],
        lag_2=context["latest_data"]["lag_2"],
        lag_3=context["latest_data"]["lag_3"]
    )


@app.route("/predict", methods=["GET", "POST"])
def predict():
    """
    Handle single sales prediction requests.
    Supports both JSON AJAX requests and standard Form POST.
    """
    if request.method == "GET":
        return redirect(url_for("dashboard"))

    model = MODEL or load_forecasting_model()
    if model is None:
        err_msg = "Model file not found. Please ensure model/sales_forecasting_model.pkl exists."
        if request.is_json:
            return jsonify({"success": False, "error": err_msg}), 500
        context = build_dashboard_context()
        return render_template("dashboard.html", **context, error_message=err_msg)

    try:
        # Extract inputs from either JSON body or Form data
        if request.is_json:
            data = request.get_json()
            year = float(data.get("year", 0))
            month = float(data.get("month", 0))
            quarter = float(data.get("quarter", 0)) if data.get("quarter") else float((month - 1) // 3 + 1)
            lag_1 = float(data.get("lag_1", 0))
            lag_2 = float(data.get("lag_2", 0))
            lag_3 = float(data.get("lag_3", 0))
        else:
            year = float(request.form.get("year", 0))
            month = float(request.form.get("month", 0))
            quarter = float(request.form.get("quarter", 0)) if request.form.get("quarter") else float((month - 1) // 3 + 1)
            lag_1 = float(request.form.get("lag_1", 0))
            lag_2 = float(request.form.get("lag_2", 0))
            lag_3 = float(request.form.get("lag_3", 0))

        # Input range validation
        if not (1 <= month <= 12):
            raise ValueError("Month must be between 1 and 12.")
        if year < 1900 or year > 2100:
            raise ValueError("Year must be a valid 4-digit year.")

        # Ensure Quarter is accurately calculated
        quarter = float((int(month) - 1) // 3 + 1)

        # Build DataFrame with EXACT required feature column order
        input_features = pd.DataFrame(
            [[year, month, quarter, lag_1, lag_2, lag_3]],
            columns=MODEL_FEATURES
        )

        # Run Prediction
        prediction_val = float(model.predict(input_features)[0])
        prediction_val = max(0.0, prediction_val)  # Floor at 0

        logger.info(f"Prediction successful for Year={year}, Month={month}: ${prediction_val:,.2f}")

        if request.is_json:
            return jsonify({
                "success": True,
                "prediction": round(prediction_val, 2),
                "formatted_prediction": f"${prediction_val:,.2f}",
                "input_data": {
                    "Year": int(year),
                    "Month": int(month),
                    "Quarter": int(quarter),
                    "Lag_1": lag_1,
                    "Lag_2": lag_2,
                    "Lag_3": lag_3
                }
            })

        # Standard Form response
        return render_template(
            "index.html",
            prediction=round(prediction_val, 2),
            error=None,
            year=int(year),
            month=int(month),
            quarter=int(quarter),
            lag_1=lag_1,
            lag_2=lag_2,
            lag_3=lag_3
        )

    except ValueError as ve:
        logger.warning(f"Invalid prediction input: {ve}")
        if request.is_json:
            return jsonify({"success": False, "error": str(ve)}), 400
        return render_template("index.html", error=str(ve), prediction=None)
    except Exception as e:
        logger.error(f"Unexpected prediction error: {e}")
        err_msg = "An error occurred during prediction. Please verify the input values."
        if request.is_json:
            return jsonify({"success": False, "error": err_msg}), 500
        return render_template("index.html", error=err_msg, prediction=None)


@app.route("/forecast", methods=["GET"])
def forecast():
    """API endpoint returning the recursive 6-month sales forecast in JSON format."""
    _, monthly_sales = load_sales_dataset()
    model = MODEL or load_forecasting_model()

    if monthly_sales is None or model is None:
        return jsonify({"success": False, "error": "Unable to generate forecast. Missing data or model."}), 500

    forecast_list = generate_6_month_forecast(monthly_sales, model)
    return jsonify({
        "success": True,
        "forecast": forecast_list,
        "count": len(forecast_list)
    })


@app.route("/download-forecast", methods=["GET"])
def download_forecast_csv():
    """Generates and downloads future_sales_forecast.csv directly from the 6-month forecast."""
    _, monthly_sales = load_sales_dataset()
    model = MODEL or load_forecasting_model()

    forecast_list = generate_6_month_forecast(monthly_sales, model)

    # In-memory CSV generation
    output = io.StringIO()
    writer = csv.writer(output)

    # Header
    writer.writerow(["Date", "Year", "Month", "Quarter", "Forecasted Sales"])

    for item in forecast_list:
        writer.writerow([
            item["Date"],
            item["Year"],
            item["Month"],
            item["Quarter"],
            item["Forecasted Sales"]
        ])

    csv_data = output.getvalue()
    output.close()

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=future_sales_forecast.csv",
            "Content-Type": "text/csv; charset=utf-8"
        }
    )


@app.route("/api/metrics", methods=["GET"])
def get_metrics():
    """API endpoint returning the model evaluation metrics."""
    return jsonify({"success": True, "metrics": MODEL_METRICS})


# ----------------------------------------------------------------------------
# HTTP Error Handlers
# ----------------------------------------------------------------------------
@app.errorhandler(404)
def not_found_error(error):
    return render_template("index.html", error="Page not found. Please return to the dashboard.", prediction=None), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template("index.html", error="Internal server error. Please try again.", prediction=None), 500


# ----------------------------------------------------------------------------
# Main Execution Entrypoint
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    logger.info(f"Starting Sales Forecasting System on http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=True)
