import streamlit as st
import pandas as pd
import os
import csv
import shutil
from pathlib import Path
import zipfile
from io import BytesIO, StringIO
from report_code import AISmarthProcessor, create_summary_excel, validate_language_files, parse_start_date, normalize_month_columns, REQUIRED_LANGUAGES

def generate_email_csv(email_list: list) -> str:
    """
    Generate CSV content from email list.
    email_list: List of (email, name, language) tuples
    Returns: CSV content as string
    """
    output = StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow(['Email', 'Name', 'Language'])
    
    # Write data rows
    for email, name, language in email_list:
        writer.writerow([email, name, language])
    
    return output.getvalue()

# --- Page Configuration ---
st.set_page_config(
    page_title="AI Samarth Report Generator",
    page_icon="📊",
    layout="wide"
)

# --- Custom Styling ---
st.markdown("""
    <style>
    .main {
        background-color: #f5f7f9;
    }
    .stButton>button {
        width: 100%;
        border-radius: 5px;
        height: 3em;
        background-color: #366092;
        color: white;
    }
    .stDownloadButton>button {
        width: 100%;
        border-radius: 5px;
        height: 3em;
        background-color: #28a745;
        color: white;
    }
    .success-text {
        color: #28a745;
        font-weight: bold;
    }
    </style>
    """, unsafe_allow_html=True)

def main():
    st.title("📊 AI Samarth Report Processor")
    st.markdown("""
    Welcome! This tool processes AI Samarth CSV files, calculates completion metrics, 
    and generates a summary Excel report.
    """)

    st.sidebar.header("Instructions")
    st.sidebar.info(f"""
    1. Upload exactly **{len(REQUIRED_LANGUAGES)} CSV files**.
    2. Ensure languages are: **{', '.join(REQUIRED_LANGUAGES)}**.
    3. Click **Process Files**.
    4. Download the Summary Excel and the Processed CSVs.
    """)

    # --- File Upload Section ---
    st.subheader("1. Upload CSV Files")
    uploaded_files = st.file_uploader(
        f"Drag and drop your {len(REQUIRED_LANGUAGES)} AI Samarth CSV files here", 
        type="csv", 
        accept_multiple_files=True
    )

    if uploaded_files:
        st.write(f"📁 Files uploaded: {len(uploaded_files)}")
        
        # Validation
        if len(uploaded_files) != len(REQUIRED_LANGUAGES):
            st.warning(f"⚠️ Please upload exactly {len(REQUIRED_LANGUAGES)} files (one for each language).")
        else:
            # Temporary directory to store files for processing
            temp_dir = Path("temp_uploads")
            temp_dir.mkdir(exist_ok=True)
            
            output_dir = Path("temp_output")
            csv_output_dir = output_dir / "Processed_CSVs"
            output_dir.mkdir(exist_ok=True)
            csv_output_dir.mkdir(exist_ok=True, parents=True)

            file_paths = []
            for uploaded_file in uploaded_files:
                file_path = temp_dir / uploaded_file.name
                with open(file_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                file_paths.append(str(file_path))

            # Validate languages
            is_valid, validation_msg = validate_language_files(file_paths)
            
            if not is_valid:
                st.error(validation_msg)
            else:
                st.success("✅ All required files present and valid!")

                # Scan for date range
                min_date = None
                max_date = None
                all_dates = []

                # Quick scan for dates
                for fp in file_paths:
                    try:
                        with open(fp, 'r', encoding='utf-8') as f:
                            reader = csv.reader(f)
                            next(reader) # Skip headers
                            # Start Date is column 12 (0-indexed)
                            for row in reader:
                                if len(row) > 12:
                                    d = parse_start_date(row[12])
                                    if d:
                                        all_dates.append(d)
                    except Exception:
                        pass
                
                if all_dates:
                    min_date = min(all_dates)
                    max_date = max(all_dates)

                st.subheader("2. Filter Settings (Optional)")
                if min_date and max_date:
                    st.info(f"📅 Found data from **{min_date.strftime('%d %b %Y')}** to **{max_date.strftime('%d %b %Y')}**")
                
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    default_start = min_date if min_date else None
                    start_date = st.date_input("Start Date", value=default_start, min_value=min_date, max_value=max_date)
                with col_d2:
                    default_end = max_date if max_date else None
                    end_date = st.date_input("End Date", value=default_end, min_value=min_date, max_value=max_date)

                if st.button("🚀 Process Files"):
                    with st.spinner("Processing data..."):
                        all_stats = []
                        processed_files = []
                        
                        # Aggregate email lists across all languages
                        aggregated_emails = {
                            '25_percent': [],  # List of (email, name, language) tuples
                            '50_percent': [],
                            '75_percent': []
                        }

                        for file_path in file_paths:
                            processor = AISmarthProcessor(file_path)
                            base_name = os.path.splitext(os.path.basename(file_path))[0]
                            output_csv_path = csv_output_dir / f"{base_name}_processed.csv"
                            
                            stats = processor.process_and_add_columns(str(output_csv_path), start_date, end_date)
                            
                            if stats:
                                language = processor.extract_language()
                                stats['language'] = language
                                stats['filename'] = os.path.basename(file_path)
                                all_stats.append(stats)
                                processed_files.append(output_csv_path)
                                
                                # Collect email lists from this file
                                email_lists = stats.get('_email_lists', {})
                                for level in ['25_percent', '50_percent', '75_percent']:
                                    for email, name in email_lists.get(level, []):
                                        aggregated_emails[level].append((email, name, language))
                                
                                # Clean up temporary email lists from stats
                                if '_email_lists' in stats:
                                    del stats['_email_lists']

                        # Normalize month columns across all files
                        normalize_month_columns(all_stats)
                        
                        # Create Summary Excel
                        summary_excel_path = output_dir / "AI_Samarth_Summary.xlsx"
                        create_summary_excel(all_stats, str(summary_excel_path))

                        st.balloons()
                        st.subheader("2. Results & Downloads")
                        
                        col1, col2 = st.columns(2)
                        
                        # Download Summary Excel
                        with col1:
                            with open(summary_excel_path, "rb") as f:
                                st.download_button(
                                    label="📥 Download Summary Excel",
                                    data=f,
                                    file_name="AI_Samarth_Summary.xlsx",
                                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                                )
                        
                        # Create ZIP of processed CSVs
                        zip_buffer = BytesIO()
                        with zipfile.ZipFile(zip_buffer, "w") as zf:
                            for pf in processed_files:
                                zf.write(pf, arcname=pf.name)
                        
                        with col2:
                            st.download_button(
                                label="📦 Download Processed CSVs (ZIP)",
                                data=zip_buffer.getvalue(),
                                file_name="Processed_CSVs.zip",
                                mime="application/zip"
                            )

                        # Display Summary Table for quick view
                        st.write("### Quick Stats Preview")
                        if start_date and end_date:
                            st.caption(f"📅 Data from **{start_date.strftime('%d %b %Y')}** to **{end_date.strftime('%d %b %Y')}**")
                        df_summary = pd.DataFrame(all_stats)
                        # Calculate cumulative started (completed + in progress)
                        df_summary['started_cumulative'] = df_summary['started_with_completion'] + df_summary['only_in_progress']
                        # Reorder columns for display
                        cols = ['language', 'total_users', 'started', 'started_cumulative', 'started_with_completion', '25_percent', '50_percent', '75_percent', '100_percent']
                        df_display = df_summary[cols].copy()
                        
                        # Rename columns for better readability
                        column_rename_map = {
                            'language': 'Course Language',
                            'total_users': 'Total Users',
                            'started': 'Total Users Started',
                            'started_cumulative': 'Started (Completed + In Progress)',
                            'started_with_completion': 'Started (Completed ≥1 Video)',
                            '25_percent': '25% Complete',
                            '50_percent': '50% Complete',
                            '75_percent': '75% Complete',
                            '100_percent': '100% Complete'
                        }
                        df_display = df_display.rename(columns=column_rename_map)
                        
                        # Add Total Row
                        numeric_cols = ['Total Users', 'Total Users Started', 'Started (Completed + In Progress)', 'Started (Completed ≥1 Video)', '25% Complete', '50% Complete', '75% Complete', '100% Complete']
                        totals = df_display[numeric_cols].sum()
                        total_row = pd.DataFrame([['TOTAL'] + totals.tolist()], columns=['Course Language'] + numeric_cols)
                        df_display = pd.concat([df_display, total_row], ignore_index=True)
                        
                        st.dataframe(df_display, use_container_width=True)
                        
                        # Email download buttons
                        st.write("### Download Email Lists")
                        email_col1, email_col2, email_col3 = st.columns(3)
                        
                        with email_col1:
                            csv_25 = generate_email_csv(aggregated_emails['25_percent'])
                            st.download_button(
                                label="📧 Download 25% Complete Emails",
                                data=csv_25,
                                file_name="25_percent_complete_emails.csv",
                                mime="text/csv"
                            )
                            st.caption(f"{len(aggregated_emails['25_percent'])} users")
                        
                        with email_col2:
                            csv_50 = generate_email_csv(aggregated_emails['50_percent'])
                            st.download_button(
                                label="📧 Download 50% Complete Emails",
                                data=csv_50,
                                file_name="50_percent_complete_emails.csv",
                                mime="text/csv"
                            )
                            st.caption(f"{len(aggregated_emails['50_percent'])} users")
                        
                        with email_col3:
                            csv_75 = generate_email_csv(aggregated_emails['75_percent'])
                            st.download_button(
                                label="📧 Download 75% Complete Emails",
                                data=csv_75,
                                file_name="75_percent_complete_emails.csv",
                                mime="text/csv"
                            )
                            st.caption(f"{len(aggregated_emails['75_percent'])} users")
                        
                        # Month-wise "At Least 1 Video" Analysis
                        st.write("### Month-wise 'At Least 1 Video' Analysis")
                        
                        # Dynamically detect all month columns with year-month format
                        import re
                        month_names = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 
                                      'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
                        month_display_names = ['January', 'February', 'March', 'April', 'May', 'June',
                                              'July', 'August', 'September', 'October', 'November', 'December']
                        
                        df_all = pd.DataFrame(all_stats)
                        
                        # Find all cumulative month columns (format: at_least_1_video_cumulative_YYYY_month)
                        cum_month_cols = []
                        cum_display_info = []  # List of (col_name, year, month_num, display_name)
                        
                        for col in df_all.columns:
                            match = re.match(r'at_least_1_video_cumulative_(\d+)_(\w+)', col)
                            if match:
                                year = int(match.group(1))
                                month_abbr = match.group(2)
                                if month_abbr in month_names:
                                    month_idx = month_names.index(month_abbr)
                                    month_num = month_idx + 1
                                    display_name = f'Up to {month_display_names[month_idx]} {year} End'
                                    cum_month_cols.append(col)
                                    cum_display_info.append((col, year, month_num, display_name))
                        
                        # Sort by year, then by month
                        cum_display_info.sort(key=lambda x: (x[1], x[2]))
                        cum_month_cols = [info[0] for info in cum_display_info]
                        cum_display_names = [info[3] for info in cum_display_info]
                        
                        # Find all monthly month columns (format: at_least_1_video_monthly_YYYY_month)
                        mon_month_cols = []
                        mon_display_info = []  # List of (col_name, year, month_num, display_name)
                        
                        for col in df_all.columns:
                            match = re.match(r'at_least_1_video_monthly_(\d+)_(\w+)', col)
                            if match:
                                year = int(match.group(1))
                                month_abbr = match.group(2)
                                if month_abbr in month_names:
                                    month_idx = month_names.index(month_abbr)
                                    month_num = month_idx + 1
                                    display_name = f'{month_display_names[month_idx]} {year} Only'
                                    mon_month_cols.append(col)
                                    mon_display_info.append((col, year, month_num, display_name))
                        
                        # Sort by year, then by month
                        mon_display_info.sort(key=lambda x: (x[1], x[2]))
                        mon_month_cols = [info[0] for info in mon_display_info]
                        mon_display_names = [info[3] for info in mon_display_info]
                        
                        # Find all exactly 1 video cumulative month columns
                        exactly_cum_month_cols = []
                        exactly_cum_display_info = []  # List of (col_name, year, month_num, display_name)
                        
                        for col in df_all.columns:
                            match = re.match(r'exactly_1_video_cumulative_(\d+)_(\w+)', col)
                            if match:
                                year = int(match.group(1))
                                month_abbr = match.group(2)
                                if month_abbr in month_names:
                                    month_idx = month_names.index(month_abbr)
                                    month_num = month_idx + 1
                                    display_name = f'Up to {month_display_names[month_idx]} {year} End'
                                    exactly_cum_month_cols.append(col)
                                    exactly_cum_display_info.append((col, year, month_num, display_name))
                        
                        # Sort by year, then by month
                        exactly_cum_display_info.sort(key=lambda x: (x[1], x[2]))
                        exactly_cum_month_cols = [info[0] for info in exactly_cum_display_info]
                        exactly_cum_display_names = [info[3] for info in exactly_cum_display_info]
                        
                        # Create tabs for cumulative, monthly, and exactly 1 video views
                        tab1, tab2, tab3 = st.tabs(["📈 Cumulative (Start to Month End)", "📅 Monthly (Month Only)", "🎯 Exactly 1 Video (Cumulative)"])
                        
                        with tab1:
                            st.write("**Cumulative Data:** Users who completed **at least 1 video** from program start to end of each month")
                            
                            if cum_month_cols:
                                cum_cols = ['language'] + cum_month_cols
                                df_cum_display = df_all[cum_cols].copy()
                                
                                # Rename columns for better display
                                df_cum_display.columns = ['Course Language'] + cum_display_names
                                
                                # Add Total Row
                                cum_totals = df_cum_display[cum_display_names].sum()
                                cum_total_row = pd.DataFrame([['TOTAL'] + cum_totals.tolist()], columns=['Course Language'] + cum_display_names)
                                df_cum_display = pd.concat([df_cum_display, cum_total_row], ignore_index=True)
                                
                                st.dataframe(df_cum_display, use_container_width=True)
                            else:
                                st.info("Month-wise cumulative data not available in this dataset.")
                        
                        with tab2:
                            st.write("**Monthly Data:** Users who completed **at least 1 video** and started in that specific month")
                            
                            if mon_month_cols:
                                mon_cols = ['language'] + mon_month_cols
                                df_mon_display = df_all[mon_cols].copy()
                                
                                # Rename columns for better display
                                df_mon_display.columns = ['Course Language'] + mon_display_names
                                
                                # Add Total Row
                                mon_totals = df_mon_display[mon_display_names].sum()
                                mon_total_row = pd.DataFrame([['TOTAL'] + mon_totals.tolist()], columns=['Course Language'] + mon_display_names)
                                df_mon_display = pd.concat([df_mon_display, mon_total_row], ignore_index=True)
                                
                                st.dataframe(df_mon_display, use_container_width=True)
                            else:
                                st.info("Month-wise monthly data not available in this dataset.")
                        
                        with tab3:
                            st.write("**Cumulative Data:** Users who completed **exactly 1 video** (not more, not less) from program start to end of each month")
                            
                            if exactly_cum_month_cols:
                                exactly_cum_cols = ['language'] + exactly_cum_month_cols
                                df_exactly_cum_display = df_all[exactly_cum_cols].copy()
                                
                                # Rename columns for better display
                                df_exactly_cum_display.columns = ['Course Language'] + exactly_cum_display_names
                                
                                # Add Total Row
                                exactly_cum_totals = df_exactly_cum_display[exactly_cum_display_names].sum()
                                exactly_cum_total_row = pd.DataFrame([['TOTAL'] + exactly_cum_totals.tolist()], columns=['Course Language'] + exactly_cum_display_names)
                                df_exactly_cum_display = pd.concat([df_exactly_cum_display, exactly_cum_total_row], ignore_index=True)
                                
                                st.dataframe(df_exactly_cum_display, use_container_width=True)
                            else:
                                st.info("Exactly 1 video cumulative data not available in this dataset.")

            # Cleanup
            # Note: In a real production app, you'd want to handle cleanup more carefully
            # but for local use this is fine.

    else:
        st.info("Please upload files to begin.")

if __name__ == "__main__":
    main()
