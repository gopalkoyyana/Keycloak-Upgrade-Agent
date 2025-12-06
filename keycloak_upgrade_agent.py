#!/usr/bin/env python3
import os
import sys
import argparse
import shutil
import subprocess
import logging
import datetime
import json
import platform
import urllib.request
import tarfile
import zipfile

# Configure logging
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

class KeycloakUpgradeAgent:
    def __init__(self, target_version, install_path, backup_dir, log_dir, dry_run, health_url):
        self.target_version = target_version
        self.install_path = os.path.abspath(install_path) if install_path else None
        self.backup_dir = os.path.abspath(backup_dir) if backup_dir else None
        self.log_dir = os.path.abspath(log_dir) if log_dir else os.path.join(os.getcwd(), f"keycloak_upgrade_logs_{TIMESTAMP}")
        self.dry_run = dry_run
        self.health_url = health_url
        self.os_type = platform.system()
        
        self.setup_logging()
        self.report = {
            "timestamp": TIMESTAMP,
            "target_version": target_version,
            "os": self.os_type,
            "steps": []
        }

    def setup_logging(self):
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)
            
        log_file = os.path.join(self.log_dir, "agent.log")
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler(sys.stdout)
            ]
        )
        logging.info(f"Logging to {self.log_dir}")

    def log_step(self, step, status, details=None):
        self.report["steps"].append({
            "step": step,
            "status": status,
            "details": details or ""
        })
        logging.info(f"Step: {step} - Status: {status}")

    def detect_installation(self):
        logging.info("Detecting Keycloak installation...")
        if not self.install_path:
            # Try to guess or ask user? For now, we expect --install-path or we assume current directory if it looks like keycloak
            if os.path.exists("bin/kc.sh") or os.path.exists("bin/kc.bat"):
                self.install_path = os.getcwd()
            else:
                logging.error("Keycloak installation path not provided and not found in current directory.")
                return False

        logging.info(f"Target installation path: {self.install_path}")
        
        # Check version
        current_version = self.get_current_version()
        logging.info(f"Current Keycloak Version: {current_version}")
        self.log_step("Detection", "Success", f"Found Keycloak at {self.install_path}, version {current_version}")
        return True

    def get_current_version(self):
        # Implementation to invoke kc.sh --version or read version file
        # Keycloak usually doesn't have a simple version file in root, but bin/kc.[sh|bat] --version works
        try:
            cmd = "kc.bat" if self.os_type == "Windows" else "./kc.sh"
            bin_path = os.path.join(self.install_path, "bin")
            
            full_cmd = os.path.join(bin_path, cmd)
            if not os.path.exists(full_cmd):
                return "Unknown (executable not found)"

            # In a dry run, we might not want to execute, but version check is safe
            result = subprocess.run([full_cmd, "--version"], capture_output=True, text=True, cwd=bin_path)
            return result.stdout.strip()
        except Exception as e:
            logging.error(f"Error checking version: {e}")
            return "Unknown"

    def check_dependencies(self):
        logging.info("Checking dependencies (Java)...")
        # specific to Keycloak: needs Java 11 or 17 or 21 depending on version.
        try:
            result = subprocess.run(["java", "-version"], capture_output=True, text=True)
            java_version = result.stderr.splitlines()[0] # java -version prints to stderr
            logging.info(f"Java detected: {java_version}")
            self.log_step("Dependency Check", "Success", f"Java detected: {java_version}")
            return True
        except FileNotFoundError:
            logging.error("Java not found! Keycloak requires Java.")
            self.log_step("Dependency Check", "Failed", "Java not found")
            return False

    def backup_installation(self):
        logging.info("Backing up current installation...")
        if self.dry_run:
            logging.info(f"[DRY RUN] Would backup {self.install_path} to {self.backup_dir}")
            return True

        if not self.backup_dir:
            self.backup_dir = os.path.join(os.path.dirname(self.install_path), "keycloak_backups")
        
        if not os.path.exists(self.backup_dir):
            os.makedirs(self.backup_dir)

        backup_name = f"keycloak_backup_{TIMESTAMP}.zip"
        backup_path = os.path.join(self.backup_dir, backup_name)
        
        try:
            # Create zip backup
            with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, dirs, files in os.walk(self.install_path):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, self.install_path)
                        zipf.write(file_path, arcname)
            
            logging.info(f"Backup created at: {backup_path}")
            self.log_step("Backup", "Success", f"Backup stored at {backup_path}")
            return True
        except Exception as e:
            logging.error(f"Backup failed: {e}")
            self.log_step("Backup", "Failed", str(e))
            return False

    def download_and_upgrade(self):
        logging.info(f"Starting upgrade to version {self.target_version}...")
        
        # URL construction (approximate, Keycloak uses GitHub releases)
        # https://github.com/keycloak/keycloak/releases/download/23.0.3/keycloak-23.0.3.zip
        download_url = f"https://github.com/keycloak/keycloak/releases/download/{self.target_version}/keycloak-{self.target_version}.zip"
        
        if self.dry_run:
            logging.info(f"[DRY RUN] Would download from {download_url}")
            logging.info(f"[DRY RUN] Would extract to side folder and migrate config.")
            return True

        # 1. Download
        temp_download_path = os.path.join(self.log_dir, f"keycloak-{self.target_version}.zip")
        try:
            logging.info(f"Downloading from {download_url}...")
            urllib.request.urlretrieve(download_url, temp_download_path)
            logging.info("Download complete.")
        except Exception as e:
            logging.error(f"Failed to download: {e}")
            self.log_step("Download", "Failed", str(e))
            return False

        # 2. Extract (Side Install)
        install_parent = os.path.dirname(self.install_path)
        new_install_path = os.path.join(install_parent, f"keycloak-{self.target_version}")
        
        try:
            logging.info(f"Extracting to {install_parent}...")
            with zipfile.ZipFile(temp_download_path, 'r') as zip_ref:
                zip_ref.extractall(install_parent)
            
            logging.info(f"Extracted to {new_install_path}")
            self.log_step("Install", "Success", f"New version at {new_install_path}")
        except Exception as e:
            logging.error(f"Extraction failed: {e}")
            self.log_step("Install", "Failed", str(e))
            return False
            
        # 3. Migrate Config
        # This is complex for Keycloak. Minimal is copying conf/keycloak.conf
        # Real world would require ./kc.sh import --file ... or checking migration guides.
        # For this agent, we will attempt to copy the keycloak.conf if it exists.
        
        old_conf = os.path.join(self.install_path, "conf", "keycloak.conf")
        new_conf = os.path.join(new_install_path, "conf", "keycloak.conf")
        
        if os.path.exists(old_conf):
            try:
                logging.info(f"Migrating configuration from {old_conf} to {new_conf}")
                shutil.copy2(old_conf, new_conf)
                self.log_step("Config Migration", "Success", "Copied keycloak.conf")
            except Exception as e:
                logging.error(f"Config migration failed: {e}")
                self.log_step("Config Migration", "Warning", f"Failed to copy config: {e}")
        else:
             self.log_step("Config Migration", "Skipped", "No local keycloak.conf found")

    def check_vulnerabilities(self):
        logging.info(f"Checking for vulnerabilities in Keycloak version {self.target_version}...")
        
        # OSV.dev API endpoint
        url = "https://api.osv.dev/v1/query"
        
        # Check org.keycloak:keycloak-parent which typically aggregates reports
        payload = {
            "version": self.target_version,
            "package": {
                "name": "org.keycloak:keycloak-parent",
                "ecosystem": "Maven"
            }
        }
        
        try:
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req) as response:
                if response.status == 200:
                    result = json.loads(response.read().decode('utf-8'))
                    vulns = result.get("vulns", [])
                    
                    if vulns:
                        logging.error(f"CRITICAL: Found {len(vulns)} vulnerabilities for Keycloak {self.target_version}!")
                        for vuln in vulns:
                            vuln_id = vuln.get("id", "Unknown ID")
                            summary = vuln.get("summary", "No summary")
                            logging.error(f"- {vuln_id}: {summary}")
                        
                        self.log_step("Vulnerability Check", "Failed", f"Found {len(vulns)} vulnerabilities")
                        return False
                    else:
                        logging.info("No vulnerabilities found.")
                        self.log_step("Vulnerability Check", "Success", "No vulnerabilities reported")
                        return True
                else:
                    logging.warning(f"Vulnerability check failed with status {response.code}")
                    self.log_step("Vulnerability Check", "Warning", f"API returned {response.code}")
                    return True # Proceed if check fails due to network/API
                    
        except Exception as e:
            logging.error(f"Error checking vulnerabilities: {e}")
            self.log_step("Vulnerability Check", "Error", str(e))
            return True # Proceed on error

    def verify_health(self):
        if not self.health_url:
             logging.info("No health URL provided, skipping verification.")
             return

        logging.info(f"Verifying health against {self.health_url}...")
        if self.dry_run:
            logging.info("[DRY RUN] Would check health endpoint.")
            return

        # Simple verification logic
        pass

    def generate_report(self):
        report_path = os.path.join(self.log_dir, "README.md")
        with open(report_path, "w") as f:
            f.write(f"# Keycloak Upgrade Report\n\n")
            f.write(f"**Date:** {self.report['timestamp']}\n")
            f.write(f"**Target Version:** {self.report['target_version']}\n")
            f.write(f"**OS:** {self.report['os']}\n\n")
            f.write("## Execution Steps\n\n")
            f.write("| Step | Status | Details |\n")
            f.write("| --- | --- | --- |\n")
            for step in self.report["steps"]:
                f.write(f"| {step['step']} | {step['status']} | {step['details']} |\n")
        
        logging.info(f"Report generated at {report_path}")

    def run(self):
        logging.info("Starting Keycloak Upgrade Agent...")
        
        if not self.detect_installation():
             return # Fatal
        
        # Check vulnerabilities before downloading or backup
        if not self.check_vulnerabilities():
             logging.error("Aborting upgrade due to reported vulnerabilities.")
             return # Fatal

        if not self.check_dependencies():
             # Non-fatal but warning? Keycloak won't run without Java.
             logging.warning("Java check failed or Java not found.")
 
        if not self.backup_installation():
             return # Fatal
 
        if not self.download_and_upgrade():
             return # Fatal
 
        self.verify_health()
        self.generate_report()
        logging.info("Agent execution completed.")

def main():
    parser = argparse.ArgumentParser(description="Keycloak Upgrade Agent")
    parser.add_argument("--target-version", required=True, help="Target Keycloak version (e.g., 23.0.3)")
    parser.add_argument("--install-path", help="Path to existing Keycloak installation")
    parser.add_argument("--backup-dir", help="Directory for backups")
    parser.add_argument("--log-dir", help="Directory for logs")
    parser.add_argument("--dry-run", action="store_true", help="Simulate execution")
    parser.add_argument("--health-url", help="URL to check after upgrade")
    
    args = parser.parse_args()
    
    agent = KeycloakUpgradeAgent(
        target_version=args.target_version,
        install_path=args.install_path,
        backup_dir=args.backup_dir,
        log_dir=args.log_dir,
        dry_run=args.dry_run,
        health_url=args.health_url
    )
    
    agent.run()

if __name__ == "__main__":
    main()
