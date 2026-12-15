# sap-btp-audit-logs-exporter
This application allow the BTP administrator to export BTP Audit Logs as a json file.

# How to use
1. Fork the repo to your local
2. update the env file
3. In your python environment, run the command below:
```
pip install -r requirements.txt
```
4. Once install is completed, run the programme:
```
python .\main.py
```

## Important Notice
1. SAP BTP Audit Logs only holds up to past 90 days of log data.
2. On export, set the time_from & time_to to a limit of 10 days per export run. Reason, the token validity may timeout because of the size of the export.
3. CATEGORY - if not set, then it will get all the logs available in the BTP Audit Logs.