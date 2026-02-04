#!/usr/bin/env python3
"""
Process Betterment statements and generate Quicken-compatible CSV files.

This script:
1. Scans directory for Betterment PDF statements
2. Identifies and filters duplicate statements
3. Extracts transactions from Roth IRA and Traditional IRA accounts
4. Generates separate Quicken CSV files for each account and period

Usage:
    python betterment_to_quicken.py [--input-dir "path"] [--output-dir "path"]
"""

import argparse
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from pypdf import PdfReader

# ============================================================================
# CONFIGURATION: Advisory Fee Transaction Format
# ============================================================================
# Advisory fees are recorded in two parts:
# 1. Sold transactions for each security (to liquidate shares for the fee)
# 2. One payment transaction per date (see options below)
#
# Choose the format that works best with your version of Quicken:
#
# Option 1: "MiscExp" - Miscellaneous Expense
#   - Simple expense transaction
#   - Uses Category field for tracking
#   - Some Quicken versions may not display Payee field
#   Format: MiscExp,date,account,,,,amount,0.00,,Betterment,Advisory fee,,Category
#
# Option 2: "Withdraw" - Cash Withdrawal
#   - Standard withdrawal transaction
#   - Should display Payee field
#   - May require additional setup in some Quicken versions
#   Format: Withdraw,date,account,,,,amount,0.00,,Betterment,Advisory fee,,Category
#
# Option 3: "XOut" - Transfer Out
#   - Transfer to another account (e.g., to track fees separately)
#   - Requires specifying a transfer account in Quicken
#   Format: XOut,date,account,,,,amount,0.00,,,Advisory fee,,Category,[TransferAccount]
#
ADVISORY_FEE_ACTION = "MiscExp"  # Change to "Withdraw" or "XOut" if needed

# ============================================================================
# CONFIGURATION: Price Precision
# ============================================================================
# Controls how many decimal places to use for share prices in the CSV.
# Higher precision (8) ensures shares × price = amount more accurately,
# which can prevent penny-off issues in Quicken's cost basis calculations.
#
# Recommended: 8 (maximum precision to avoid rounding errors)
# If you experience import issues, try: 6 or 4
#
PRICE_DECIMAL_PLACES = 8
# ============================================================================


class BettermentStatement:
    """Represents a Betterment statement with account transactions."""

    def __init__(self, pdf_path: Path):
        self.pdf_path = pdf_path
        self.statement_period = None
        self.start_date = None
        self.end_date = None
        self.roth_transactions = []
        self.traditional_transactions = []
        self.roth_account_number = None
        self.traditional_account_number = None

    def parse(self) -> bool:
        """Parse the PDF statement and extract transactions."""
        try:
            with open(self.pdf_path, "rb") as file:
                pdf_reader = PdfReader(file)

                # Extract text from all pages
                full_text = ""
                for page in pdf_reader.pages:
                    full_text += page.extract_text() + "\n"

                # Extract statement period
                if not self._extract_statement_period(full_text):
                    return False

                # Extract transactions for both accounts
                self._extract_roth_transactions(full_text)
                self._extract_traditional_transactions(full_text)

                return True

        except Exception as e:
            print(f"Error parsing {self.pdf_path.name}: {e}")
            return False

    def _extract_statement_period(self, text: str) -> bool:
        """Extract the statement period from the PDF."""
        # Pattern 1: Very old format "October 1, 2015 - December 31, 2015" (comma after year in both dates)
        very_old_format = (
            r"(\w+)\s+(\d{1,2}),\s+(\d{4})\s*-\s*(\w+)\s+(\d{1,2}),\s+(\d{4})"
        )
        match = re.search(very_old_format, text)
        if match:
            start_month = match.group(1)
            start_day = match.group(2)
            start_year = match.group(3)
            end_month = match.group(4)
            end_day = match.group(5)
            end_year = match.group(6)

            try:
                self.start_date = datetime.strptime(
                    f"{start_month} {start_day} {start_year}", "%B %d %Y"
                )
                self.end_date = datetime.strptime(
                    f"{end_month} {end_day} {end_year}", "%B %d %Y"
                )
                # Use the end month for the period
                self.statement_period = f"{end_year}-{self.end_date.month:02d}"
                return True
            except ValueError:
                pass

        # Pattern 2: Old format "February 1, 2021 - February 28, 2021" (comma after day only)
        old_format_pattern = (
            r"(\w+)\s+(\d{1,2}),\s+(\d{4})\s*-\s*(\w+)\s+(\d{1,2}),\s+(\d{4})"
        )
        match = re.search(old_format_pattern, text)
        if match:
            start_month = match.group(1)
            start_day = match.group(2)
            start_year = match.group(3)
            end_month = match.group(4)
            end_day = match.group(5)
            end_year = match.group(6)

            try:
                self.start_date = datetime.strptime(
                    f"{start_month} {start_day} {start_year}", "%B %d %Y"
                )
                self.end_date = datetime.strptime(
                    f"{end_month} {end_day} {end_year}", "%B %d %Y"
                )
                # Use the end month for the period
                self.statement_period = f"{end_year}-{self.end_date.month:02d}"
                return True
            except ValueError:
                pass

        # Pattern 3: Monthly format "December 1–31, 2025"
        monthly_pattern = r"(\w+)\s+(\d{1,2})[–-](\d{1,2}),\s+(\d{4})"
        match = re.search(monthly_pattern, text)
        if match:
            month_name = match.group(1)
            year = match.group(4)

            try:
                month_num = datetime.strptime(month_name, "%B").month
                self.start_date = datetime(int(year), month_num, int(match.group(2)))
                self.end_date = datetime(int(year), month_num, int(match.group(3)))
                self.statement_period = f"{year}-{month_num:02d}"
                return True
            except ValueError:
                pass

        # Pattern 4: Quarterly format "October 1 - December 31, 2024"
        quarterly_pattern = r"(\w+)\s+(\d{1,2})\s*[–-]\s*(\w+)\s+(\d{1,2}),\s+(\d{4})"
        match = re.search(quarterly_pattern, text)
        if match:
            start_month = match.group(1)
            start_day = match.group(2)
            end_month = match.group(3)
            end_day = match.group(4)
            year = match.group(5)

            try:
                self.start_date = datetime.strptime(
                    f"{start_month} {start_day} {year}", "%B %d %Y"
                )
                self.end_date = datetime.strptime(
                    f"{end_month} {end_day} {year}", "%B %d %Y"
                )
                # Use the end month for the period
                self.statement_period = f"{year}-{self.end_date.month:02d}"
                return True
            except ValueError:
                pass

        # Pattern 5: Try abbreviated month names "Dec 1–31, 2025"
        monthly_abbrev_pattern = r"(\w{3})\s+(\d{1,2})[–-](\d{1,2}),\s+(\d{4})"
        match = re.search(monthly_abbrev_pattern, text)
        if match:
            month_abbrev = match.group(1)
            year = match.group(4)

            try:
                month_num = datetime.strptime(month_abbrev, "%b").month
                self.start_date = datetime(int(year), month_num, int(match.group(2)))
                self.end_date = datetime(int(year), month_num, int(match.group(3)))
                self.statement_period = f"{year}-{month_num:02d}"
                return True
            except ValueError:
                pass

        return False

    def _extract_roth_transactions(self, text: str):
        """Extract Roth IRA transactions."""
        # Find Roth IRA section (various formats across years)
        roth_match = re.search(
            r"Roth IRA\s+.*?Account #(\d+)", text, re.DOTALL | re.IGNORECASE
        )
        if roth_match:
            self.roth_account_number = roth_match.group(1)
        elif re.search(r"Roth\s+(Individual\s+)?IRA", text, re.IGNORECASE):
            # Account exists but no account number found (older format)
            self.roth_account_number = "Unknown"
            roth_match = True  # Mark as found

        # Only process if account exists
        if not roth_match:
            self.roth_transactions = []
            return

        # Extract all transactions from the Quarterly Activity Detail section
        activity_transactions = self._parse_all_transactions(text, "Roth IRA")

        # Extract dividend payments from Dividend Payment Detail section
        dividend_payments = self._parse_dividend_payment_details(text, "Roth IRA")

        # Combine both lists, removing duplicates
        # (dividends that were reinvested will appear in both sections)
        self.roth_transactions = self._merge_dividend_transactions(
            activity_transactions, dividend_payments
        )

    def _extract_traditional_transactions(self, text: str):
        """Extract Traditional IRA transactions."""
        # Find Traditional IRA section (various formats across years)
        trad_match = re.search(
            r"Traditional IRA\s+.*?Account #(\d+)", text, re.DOTALL | re.IGNORECASE
        )
        if trad_match:
            self.traditional_account_number = trad_match.group(1)
        elif re.search(r"Traditional\s+(Individual\s+)?IRA", text, re.IGNORECASE):
            # Account exists but no account number found (older format)
            self.traditional_account_number = "Unknown"
            trad_match = True  # Mark as found

        # Only process if account exists
        if not trad_match:
            self.traditional_transactions = []
            return

        # Extract all transactions from the Quarterly Activity Detail section
        activity_transactions = self._parse_all_transactions(text, "Traditional IRA")

        # Extract dividend payments from Dividend Payment Detail section
        dividend_payments = self._parse_dividend_payment_details(
            text, "Traditional IRA"
        )

        # Combine both lists, removing duplicates
        self.traditional_transactions = self._merge_dividend_transactions(
            activity_transactions, dividend_payments
        )

    def _parse_all_transactions(self, text: str, account_type: str) -> List[Dict]:
        """Parse all transactions for a specific account type from the entire document."""
        transactions = []
        lines = text.split("\n")

        # Track which account section we're in
        current_section = None
        in_activity_section = False
        last_transaction_type = (
            None  # Track transaction type for multi-line 2015 format
        )
        last_date = None  # Track date for multi-line 2015 format

        # Debug: Track if we ever find this account type
        found_account_header = False

        for i, line in enumerate(lines):
            line_stripped = line.strip()
            line_lower = line_stripped.lower()

            # Detect account section headers - handle both old and new formats
            # New format: "Roth IRA" on its own line
            # Old format: "ROTH IRA (ACCT # 268011226826190)" or "Roth Individual Retirement Account"
            if (
                line_stripped == "Roth IRA"
                or "ROTH IRA" in line_stripped
                or "Roth Individual Retirement Account" in line_stripped
            ):
                current_section = "Roth IRA"
                if account_type == "Roth IRA":
                    found_account_header = True
            elif (
                line_stripped == "Traditional IRA"
                or "TRADITIONAL IRA" in line_stripped
                or "Traditional Individual Retirement Account" in line_stripped
            ):
                current_section = "Traditional IRA"
                if account_type == "Traditional IRA":
                    found_account_header = True

            # Detect activity sections (case-insensitive)
            # Handles: "MONTHLY ACTIVITY DETAIL", "Monthly Activity Detail", "QUARTERLY ACTIVITY DETAIL",
            # "Quarterly Activity Detail", "DIVIDEND PAYMENT DETAIL", "Dividend Payment Detail"
            if (
                "activity detail" in line_lower
                or "dividend payment detail" in line_lower
            ):
                in_activity_section = True
                continue

            # Also detect "CASH ACTIVITY (IRA)" sections for 2015-era statements
            if "cash activity" in line_lower and "ira" in line_lower:
                in_activity_section = True
                continue

            # Stop when we hit other major sections
            if any(
                marker in line
                for marker in ["SWEEP ACCOUNT", "SECURITIES ACCOUNT", "THE FINE PRINT"]
            ):
                in_activity_section = False
                last_transaction_type = None
                last_date = None

            # Only process transaction lines if we're in the correct account's activity section
            if current_section == account_type and in_activity_section:
                # New format: Lines starting with a date
                # "Dec 1 2025 Sale - Rebalance $78.51 GSLC..."
                date_match_new = re.match(
                    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{4}",
                    line_stripped,
                )

                # Old format: Transaction type first, then date
                # "Dividend Reinvestment Feb 8 2021 EMB $114.11..."
                date_match_old = re.search(
                    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{4}",
                    line_stripped,
                )

                # 2015 continuation line: "Stocks / VTV $82.08 79.462 $6,522.21"
                # Mid-2016 continuation line: "LQD $121.64 0.018 $2.16 5.908 $718.61"
                continuation_match = re.match(
                    r"^(?:(Stocks|Bonds)\s*/\s*)?([A-Z]{2,5})\s*([\$\d,\.]+)\s*([\-\d\.]+)\s*([\$\d,\.]+)",
                    line_stripped,
                )

                if date_match_new or date_match_old:
                    # This is a new transaction line with a date
                    transaction = self._parse_transaction_from_line(line_stripped)
                    if transaction:
                        # Update tracking for multi-line transactions
                        last_transaction_type = transaction.get("description", "")
                        last_date = transaction.get("date", "")
                        transactions.append(transaction)
                elif continuation_match and last_transaction_type and last_date:
                    # This is a continuation line - parse it and use the last transaction type and date
                    transaction = self._parse_transaction_from_line(line_stripped)
                    if transaction:
                        # Inherit the transaction type and date from the previous line
                        transaction["description"] = last_transaction_type
                        transaction["date"] = last_date
                        transactions.append(transaction)

        # Debug output if verbose
        if not found_account_header and account_type == "Traditional IRA":
            # Check if document mentions Traditional IRA at all
            if "traditional" in text.lower() and "ira" in text.lower():
                pass  # Found text but no header - might be mentioned elsewhere
            # If we're looking for Traditional but only found Roth, that's expected

        return transactions

    def _parse_dividend_payment_details(
        self, text: str, account_type: str
    ) -> List[Dict]:
        """Parse the Dividend Payment Detail section to capture all dividend income.

        This section lists all dividends paid, including those that weren't reinvested.
        Format: "Dec 30 2015 BNDX Vanguard Total International Bond ETF $3.67"
        """
        dividend_transactions = []
        lines = text.split("\n")

        in_dividend_section = False

        for i, line in enumerate(lines):
            line_stripped = line.strip()
            line_lower = line.lower()

            # Detect dividend payment detail section
            if "dividend payment detail" in line_lower:
                in_dividend_section = True
                continue

            # Stop at next major section
            if in_dividend_section and (
                "quarterly activity detail" in line_lower
                or "monthly activity detail" in line_lower
                or "cash activity" in line_lower
                or "the fine print" in line_lower
            ):
                break

            # Parse dividend lines
            # For now, collect ALL dividends and we'll filter by account later if needed
            if in_dividend_section and line_stripped:
                # Pattern: "Dec 30 2015 BNDX Vanguard Total International Bond ETF $3.67"
                # Or: "Mar 21 2016 VWO Vanguard FTSE Emerging Markets $7.43"
                dividend_pattern = r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\s+(\d{4})\s+([A-Z]{2,5})\s+.*?\$(\d+\.\d{2})"
                match = re.match(dividend_pattern, line_stripped)

                if match:
                    month_str = match.group(1)
                    day_str = match.group(2)
                    year_str = match.group(3)
                    ticker = match.group(4)
                    amount = match.group(5)

                    try:
                        trans_date = datetime.strptime(
                            f"{month_str} {day_str} {year_str}", "%b %d %Y"
                        )

                        dividend_transactions.append(
                            {
                                "date": trans_date.strftime("%Y-%m-%d"),
                                "description": "Dividend",
                                "ticker": ticker,
                                "shares": "",  # Empty for cash dividend (not "0")
                                "price": "",
                                "amount": amount,
                                "cashflow": amount,
                            }
                        )
                    except ValueError:
                        pass

        return dividend_transactions

    def _merge_dividend_transactions(
        self, activity_transactions: List[Dict], dividend_payments: List[Dict]
    ) -> List[Dict]:
        """Merge dividend payments with activity transactions.

        Dividends that were reinvested appear in both sections. We want to keep the
        reinvestment transactions (which have share details) and add any cash dividends
        that weren't reinvested.

        Note: We include ALL dividends from the Dividend Payment Detail section, even
        those from prior periods, as they may not have been included in previous statements.
        """
        # Create a set of (date, ticker) tuples for dividends that were reinvested
        reinvested_dividends = set()
        for trans in activity_transactions:
            if trans.get("description") in ["Dividend", "Dividend Reinvestment"]:
                # Mark this dividend as reinvested
                reinvested_dividends.add((trans["date"], trans["ticker"]))

        # Add cash dividends that weren't reinvested
        cash_dividends = []
        for div in dividend_payments:
            key = (div["date"], div["ticker"])
            if key not in reinvested_dividends:
                # This dividend was NOT reinvested, so add it as a cash dividend
                cash_dividends.append(div)

        # Combine and sort by date
        all_transactions = activity_transactions + cash_dividends
        all_transactions.sort(key=lambda x: x["date"])

        return all_transactions

    def _parse_transaction_from_line(self, line: str) -> Optional[Dict]:
        """Parse a transaction from a complete line."""
        # Strip allocation description prefix (e.g., "(90% Stocks, 10% Bonds)")
        # This appears on the first line of rebalance/allocation transactions
        line = re.sub(r"^\([^)]+\)\s*", "", line)

        # Try to extract date - could be at start or in middle
        date_search = re.search(
            r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\s+(\d{4})",
            line,
        )

        # Check if this is a continuation line (no date, just security info)
        # 2015: "Stocks / VTV ..."  or Mid-2016: "LQD $121.64 ..."
        continuation_check = re.match(
            r"^(?:(Stocks|Bonds)\s*/\s*)?([A-Z]{2,5})\s*([\$\d,\.]+)", line
        )
        if continuation_check and not date_search:
            # This is a continuation line - parse it but don't set the date yet
            transaction = self._parse_transaction_details(line)
            if transaction:
                # Date will be filled in by the caller
                transaction["date"] = None
                return transaction
            return None

        if not date_search:
            return None

        month_str = date_search.group(1)
        day_str = date_search.group(2)
        year_str = date_search.group(3)

        try:
            trans_date = datetime.strptime(
                f"{month_str} {day_str} {year_str}", "%b %d %Y"
            )
        except ValueError:
            return None

        # For old format, transaction type comes BEFORE the date
        # For 2015 format, date comes FIRST
        # For new format, date comes first

        # Check if this looks like 2015 format (has "Stocks / " or "Bonds / " pattern)
        is_2015_format = re.search(r"(Stocks|Bonds)\s*/\s*[A-Z]{2,5}", line)

        if date_search.start() == 0 and not is_2015_format:
            # New format: date at start, transaction after date
            rest_of_line = line[date_search.end() :].strip()
        elif is_2015_format:
            # 2015 format: date at start, needs full line for parsing
            rest_of_line = line
        else:
            # Old 2021 format: transaction info before date, pass whole line
            rest_of_line = line

        # Parse different transaction types
        transaction = self._parse_transaction_details(rest_of_line)

        if transaction:
            transaction["date"] = trans_date.strftime("%Y-%m-%d")
            return transaction

        return None

    def _parse_transaction_details(self, line: str) -> Optional[Dict]:
        """Parse transaction details from the line after the date."""
        # Cash activity format (2015): "Dec 31 2015 Roth IRA Transfer from Securities Account $193.78 $193.78"
        # Pattern: Date Goal Description Transaction Balance
        cash_activity_pattern = r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{4}\s+(Roth IRA|Traditional IRA)\s+(Transfer from Securities Account|Transfer to Securities Account|Payment of Dividends|Settlement of Securities Purchase|Goal-to-goal Transfer)\s+([\-\$\d,\.()]+)"
        match = re.match(cash_activity_pattern, line)
        if match:
            goal = match.group(2)
            description = match.group(3)
            amount = (
                match.group(4)
                .replace("$", "")
                .replace(",", "")
                .replace("(", "-")
                .replace(")", "")
            )

            # Map cash activities to Quicken actions
            if "Dividend" in description:
                action = "Div"
            elif "Transfer" in description:
                action = "XIn" if "from" in description.lower() else "XOut"
            else:
                action = "MiscInc" if not amount.startswith("-") else "MiscExp"

            return {
                "description": description,
                "cashflow": amount,
                "ticker": "",
                "price": "",
                "shares": "",
                "amount": amount,
            }

        # 2015 format continuation line (no date): "Stocks / VTV $82.08 79.462 $6,522.21"
        # Also handles negative values like Advisory Fees: "Bonds / BND $80.76 -0.035 -$2.81"
        # Mid-2016 continuation (no portfolio prefix): "LQD $121.64 0.018 $2.16 5.908 $718.61"
        # This is a continuation of a multi-line transaction
        continuation_pattern = r"^(?:(Stocks|Bonds)\s*/\s*)?([A-Z]{2,5})\s*([\$\d,\.]+)\s*([\-\d\.]+)\s*([\-\$\d,\.]+)"
        match = re.match(continuation_pattern, line)
        if match:
            portfolio = match.group(1)
            ticker = match.group(2)
            price = match.group(3).replace("$", "").replace(",", "")
            shares = match.group(4)
            amount = match.group(5).replace("$", "").replace(",", "")

            # For continuation lines, we'll use a generic description
            # The actual transaction type is on the first line
            return {
                "description": "Continuation",  # Will be replaced by parent transaction type
                "cashflow": amount,
                "ticker": ticker,
                "price": price,
                "shares": shares,
                "amount": amount,
            }

        # 2015/2016 format first line: "Dec 8 2015 Direct IRA Transfer Stocks / VTI $105.81 61.641 $6,522.23"
        # Also handles 2016 format: "Jan 4 2016 Dividend Reinvestment Stocks / VWO $31.60 0.822 $25.99 130.339 $4,118.72"
        # Also handles negative values: "Dec 31 2015 Advisory Fee Bonds / BND $80.76 -0.035 -$2.81 15.978 $1,290.39"
        # Pattern: Date Transaction Portfolio/Fund Price Shares Value [optional: running shares and balance]
        very_old_format = r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{4}\s+(Direct IRA Transfer|Dividend Reinvestment|Dividend|Advisory Fee|Deposit|Withdrawal|Allocation|Rebalance|Portfolio Update)\s+(Stocks|Bonds)\s*/\s*([A-Z]{2,5})\s*([\$\d,\.]+)\s*([\-\d\.]+)\s*([\-\$\d,\.]+)"
        match = re.match(very_old_format, line)
        if match:
            transaction_type = match.group(2)
            portfolio = match.group(3)  # Stocks or Bonds
            ticker = match.group(4)
            price = match.group(5).replace("$", "").replace(",", "")
            shares = match.group(6)
            amount = match.group(7).replace("$", "").replace(",", "")

            return {
                "description": transaction_type,
                "cashflow": amount if amount else "",
                "ticker": ticker,
                "price": price,
                "shares": shares,
                "amount": amount if amount else "",
            }

        # Mid-2016 format (no portfolio prefix, date already stripped):
        # "Dividend Reinvestment VEA $36.09 0.240 $8.65 425.881 $15,370.06"
        # Pattern: Transaction Fund Price Shares Value [running shares] [running value]
        mid_2016_format = r"^(Dividend Reinvestment|Advisory Fee|Deposit|Withdrawal|Allocation|Rebalance|Portfolio Update)\s+([A-Z]{2,5})\s*([\$\d,\.]+)\s*([\-\d\.]+)\s*([\-\$\d,\.]+)"
        match = re.match(mid_2016_format, line)
        if match:
            transaction_type = match.group(1)
            ticker = match.group(2)
            price = match.group(3).replace("$", "").replace(",", "")
            shares = match.group(4)
            amount = match.group(5).replace("$", "").replace(",", "")

            return {
                "description": transaction_type,
                "cashflow": amount if amount else "",
                "ticker": ticker,
                "price": price,
                "shares": shares,
                "amount": amount if amount else "",
            }

        # Old 2021 format (table-based): "Dividend Reinvestment Feb 8 2021 EMB $114.11 0.158 $18.01 20.542 $2,344.02"
        # Pattern: Transaction_Type Date Fund Price Shares Value ...
        old_table_pattern = r"^(Dividend Reinvestment|Advisory Fee|Deposit|Withdrawal|Allocation|Rebalance|Portfolio Update)\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{4}\s+([A-Z]{2,5})?\s*([\$\d,\.]+)?\s*([\-\d\.]+)?\s*([\$\d,\.]+)?"
        match = re.match(old_table_pattern, line)
        if match:
            transaction_type = match.group(1)
            ticker = match.group(3) if match.group(3) else ""
            price = (
                match.group(4).replace("$", "").replace(",", "")
                if match.group(4)
                else ""
            )
            shares = match.group(5) if match.group(5) else ""
            amount = (
                match.group(6).replace("$", "").replace(",", "")
                if match.group(6)
                else ""
            )

            return {
                "description": transaction_type,
                "cashflow": amount if amount else "",
                "ticker": ticker,
                "price": price,
                "shares": shares,
                "amount": amount if amount else "",
            }

        # New format patterns below...

        # Pattern 1: Sale/Purchase with full details
        # "Sale - Rebalance $78.51 GSLC $131.71 0.596045 $78.51"
        # "Purchase -$78.51 GCOR $41.65 1.884994 $78.51"
        trade_pattern = r"(Sale|Purchase|Bought|Sold).*?([\-\$\d,\.]+)\s+([A-Z]{3,5})\s+([\$\d,\.]+)\s+([\d\.]+)\s+([\$\d,\.]+)"
        match = re.search(trade_pattern, line)
        if match:
            action = match.group(1)
            description = line.split(match.group(2))[0].strip()
            cashflow = match.group(2)
            ticker = match.group(3)
            price = match.group(4).replace("$", "").replace(",", "")
            shares = match.group(5)
            amount = match.group(6).replace("$", "").replace(",", "")

            return {
                "description": description if description else action,
                "cashflow": cashflow,
                "ticker": ticker,
                "price": price,
                "shares": shares,
                "amount": amount,
            }

        # Pattern 2: Dividend Payment
        # "Dividend Payment $1.30 VGLT"
        div_pattern = r"Dividend Payment\s+([\$\d,\.]+)\s+([A-Z]{3,5})"
        match = re.search(div_pattern, line)
        if match:
            amount = match.group(1).replace("$", "").replace(",", "")
            ticker = match.group(2)
            return {
                "description": "Dividend Payment",
                "cashflow": amount,
                "ticker": ticker,
                "price": "",
                "shares": "",
                "amount": amount,
            }

        # Pattern 3: Fees
        # "Advisory Fee -$41.39"
        fee_pattern = (
            r"(Advisory Fee|Outbound Transfer Fee|Early.*?Fee)\s+([\-\$\d,\.]+)"
        )
        match = re.search(fee_pattern, line)
        if match:
            description = match.group(1)
            amount = match.group(2).replace("$", "").replace(",", "")
            return {
                "description": description,
                "cashflow": amount,
                "ticker": "",
                "price": "",
                "shares": "",
                "amount": amount,
            }

        # Pattern 4: Transfers/Rollovers
        # "Outgoing IRA Rollover -$206,689.45"
        transfer_pattern = r"(Outgoing.*?Rollover|Incoming.*?Transfer)\s+([\-\$\d,\.]+)"
        match = re.search(transfer_pattern, line)
        if match:
            description = match.group(1)
            amount = match.group(2).replace("$", "").replace(",", "")
            return {
                "description": description,
                "cashflow": amount,
                "ticker": "",
                "price": "",
                "shares": "",
                "amount": amount,
            }

        # Pattern 5: Portfolio Update (informational, skip these)
        if "Portfolio Update" in line:
            return None

        return None

    def get_duplicate_key(self) -> str:
        """Return a unique key for identifying duplicate statements."""
        return f"{self.statement_period}"

    def __str__(self):
        return f"Statement {self.statement_period}: Roth={len(self.roth_transactions)} Traditional={len(self.traditional_transactions)}"


class QuickenCSVGenerator:
    """Generate Quicken-compatible CSV files from Betterment transactions."""

    def __init__(self, account_name: str):
        self.account_name = account_name

    def _adjust_price_for_exact_amount(
        self, shares: str, price: str, amount: str
    ) -> str:
        """Adjust price so that shares × price = amount exactly.

        This ensures cost basis is accurate in Quicken by making the math work out perfectly.
        """
        try:
            shares_float = float(shares) if shares else 0.0
            amount_float = float(amount) if amount else 0.0

            if shares_float > 0 and amount_float > 0:
                # Calculate the exact price needed
                adjusted_price = amount_float / shares_float
                # Return with configured precision
                return f"{adjusted_price:.{PRICE_DECIMAL_PLACES}f}"
            else:
                # Return original price if we can't calculate
                return price
        except (ValueError, TypeError, ZeroDivisionError):
            # Return original price on any error
            return price

    def generate_csv(self, transactions: List[Dict], output_path: Path) -> bool:
        """Generate Quicken CSV file from transactions."""
        if not transactions:
            return False

        # CSV header matching Quicken template
        header = "action,date,account,security,optionalSymbol,shares,price,amount,commissionFee,num,payee,memo,clearedStatus,category,tag,transferAccount,basisDate"

        lines = [header]

        # Group advisory fees by date to create one check per date
        advisory_fees_by_date = {}

        for trans in transactions:
            # Determine action based on description
            action = self._get_quicken_action(trans["description"])

            if not action:
                continue  # Skip transactions that don't map to Quicken actions

            # Extract variables early so they're available for all code paths
            date = trans["date"]
            ticker = trans.get("ticker", "")
            security_name = ticker  # Use ticker as security name for now
            shares = trans.get("shares", "")
            price = trans.get("price", "")
            amount = trans.get("amount", "")
            memo = trans.get("description", "")

            # For transactions marked as 'BuyOrSell', determine based on shares
            if action == "BuyOrSell":
                try:
                    shares_float = float(shares) if shares else 0.0
                    action = "Bought" if shares_float > 0 else "Sold"
                except (ValueError, TypeError):
                    action = "Bought"  # Default to Bought if can't parse

            # Normalize action names from various statement formats
            if action == "Sale":
                action = "Sold"
            elif action == "Purchase":
                action = "Bought"

            # For dividend reinvestments from Quarterly Activity Detail
            # These should be recorded as Bought only (the Div was already recorded
            # in Dividend Payment Detail section when cash was received)
            if action in ["Div", "ReinvDiv"]:
                try:
                    shares_float = float(shares) if shares else 0.0
                    amount_float = float(amount) if amount else 0.0
                    # If amount > 0 and from Quarterly Activity Detail, it's a reinvestment
                    # (Even if shares rounds to 0.000, there's still a purchase amount)
                    if amount_float > 0 and "Reinvestment" in memo:
                        # Adjust price to ensure shares × price = amount exactly
                        adjusted_price = self._adjust_price_for_exact_amount(
                            shares, price, amount
                        )

                        # Reinvestment: Buy shares with dividend cash (Div was already recorded)
                        buy_line = (
                            f"Bought,{date},{self.account_name},"
                            f"{security_name},{ticker},"
                            f"{shares},{adjusted_price},{amount},"
                            f"0.00,,,Reinvestment of dividend"
                        )
                        lines.append(buy_line)

                        continue  # Skip the regular line generation below
                    else:
                        # Cash dividend (shares = 0 or no "Reinvestment" in description)
                        action = "Div"
                except (ValueError, TypeError):
                    action = "Div"  # Default to cash dividend if can't parse

            # Special handling for Advisory Fee transactions
            if action == "MiscExp" and "advisory fee" in memo.lower():
                # For Advisory Fees, create:
                # 1. Sell the shares (done here)
                # 2. One Withdraw transaction per date (done at the end)

                # Transaction 1: Sell the shares
                # Use the parsed values directly to preserve precision
                try:
                    # Get absolute values for the sell transaction
                    shares_str = (
                        shares.lstrip("-") if shares else "0"
                    )  # Remove negative sign
                    amount_str = (
                        amount.lstrip("-") if amount else ""
                    )  # Remove negative sign

                    # Calculate amount if not provided (some statement formats don't include it)
                    if not amount_str or amount_str == "0":
                        try:
                            shares_float = float(shares_str) if shares_str else 0.0
                            price_float = float(price) if price else 0.0
                            calculated_amount = abs(shares_float * price_float)
                            amount_str = f"{calculated_amount:.2f}"
                        except (ValueError, TypeError):
                            amount_str = "0"

                    # Only create sell transaction if we have valid ticker and shares
                    if ticker and shares and shares != "0":
                        sell_line = (
                            f"Sold,{date},{self.account_name},"
                            f"{security_name},{ticker},"
                            f"{shares_str},{price},{amount_str},"
                            f"0.00,,,Shares sold for advisory fee"
                        )
                        lines.append(sell_line)

                    # Accumulate the fee amount for the Withdraw transaction
                    try:
                        fee_amount = float(amount_str)
                        if date not in advisory_fees_by_date:
                            advisory_fees_by_date[date] = 0.0
                        advisory_fees_by_date[date] += fee_amount
                    except (ValueError, TypeError):
                        pass

                except (ValueError, TypeError):
                    # If parsing fails, fall through to regular handling
                    pass

                continue  # Skip the regular line generation below

            # Build the CSV line for non-Advisory Fee transactions
            # For Bought transactions, adjust price to ensure shares × price = amount exactly
            # For Sold transactions, ensure shares and amount are positive (Quicken expects positive values)
            if action == "Sold":
                # Remove negative signs from shares and amount for sale transactions
                shares = shares.lstrip("-") if shares else shares
                amount = amount.lstrip("-") if amount else amount
                adjusted_price = price.lstrip("-") if price else price
            elif action == "Bought" and shares and amount:
                adjusted_price = self._adjust_price_for_exact_amount(
                    shares, price, amount
                )
            else:
                adjusted_price = price

            # Format amount with 2 decimal places to ensure consistency (e.g., "1.9" -> "1.90")
            if amount:
                try:
                    amount = f"{float(amount):.2f}"
                except (ValueError, TypeError):
                    pass  # Keep original if can't convert

            line = (
                f"{action},{date},{self.account_name},"
                f"{security_name},{ticker},"
                f"{shares},{adjusted_price},{amount},"
                f"0.00,,,{memo}"
            )

            lines.append(line)

        # Add payment transactions for advisory fees (one per date)
        # Format is configurable via ADVISORY_FEE_ACTION setting at top of file
        for date in sorted(advisory_fees_by_date.keys()):
            total_fee = advisory_fees_by_date[date]

            if ADVISORY_FEE_ACTION == "MiscExp":
                # Miscellaneous Expense - uses category for tracking
                fee_line = (
                    f"MiscExp,{date},{self.account_name},"
                    f",,"  # No security/symbol
                    f",,{total_fee:.2f},"  # No shares/price, just amount
                    f"0.00,,"  # No commission/num
                    f"Betterment,"  # Payee
                    f"Advisory fee,"  # Memo
                    f","  # Cleared status
                    f"Investment Expense:Advisory Fee"
                )  # Category

            elif ADVISORY_FEE_ACTION == "Withdraw":
                # Cash Withdrawal - should display payee
                fee_line = (
                    f"Withdraw,{date},{self.account_name},"
                    f",,"  # No security/symbol
                    f",,{total_fee:.2f},"  # No shares/price, just amount
                    f"0.00,,"  # No commission/num
                    f"Betterment,"  # Payee
                    f"Advisory fee,"  # Memo
                    f","  # Cleared status
                    f"Investment Expense:Advisory Fee"
                )  # Category

            elif ADVISORY_FEE_ACTION == "XOut":
                # Transfer Out - requires transfer account setup in Quicken
                fee_line = (
                    f"XOut,{date},{self.account_name},"
                    f",,"  # No security/symbol
                    f",,{total_fee:.2f},"  # No shares/price, just amount
                    f"0.00,,"  # No commission/num
                    f","  # No payee for transfers
                    f"Advisory fee,"  # Memo
                    f","  # Cleared status
                    f"Investment Expense:Advisory Fee,"  # Category
                    f","  # Tag
                    f"[Advisory Fees]"
                )  # Transfer account
            else:
                # Default to MiscExp if unknown action
                fee_line = (
                    f"MiscExp,{date},{self.account_name},"
                    f",,,,{total_fee:.2f},0.00,,Betterment,Advisory fee,,Investment Expense:Advisory Fee"
                )

            lines.append(fee_line)

        # Write to file
        if lines and len(lines) > 1:  # More than just header
            csv_content = "\n".join(lines)
            output_path.write_text(csv_content)
            return True

        return False

    def _get_quicken_action(self, description: str) -> Optional[str]:
        """Map Betterment transaction description to Quicken action."""
        desc_lower = description.lower()

        # Buy/Sell transactions
        if "purchase" in desc_lower or "buy" in desc_lower or "bought" in desc_lower:
            return "Bought"
        elif "sale" in desc_lower or "sell" in desc_lower or "sold" in desc_lower:
            return "Sold"

        # Dividends - distinguish between reinvestment and payment
        elif "dividend" in desc_lower:
            if "reinvestment" in desc_lower:
                return "ReinvDiv"  # Dividend reinvestment (buys more shares)
            else:
                return "Div"  # Dividend payment (cash)

        # Fees
        elif "advisory fee" in desc_lower or "fee" in desc_lower:
            return "MiscExp"

        # Transfers (IRA rollovers, account transfers)
        elif "rollover" in desc_lower:
            return "XOut"

        # Direct IRA Transfer, Allocation, Rebalance, etc. - these are buys/sells
        # Check shares to determine if buy or sell
        elif (
            "transfer" in desc_lower
            or "allocation" in desc_lower
            or "rebalance" in desc_lower
            or "deposit" in desc_lower
            or "withdrawal" in desc_lower
        ):
            # These will be determined by share amount (handled in generate_csv)
            return "BuyOrSell"

        # Continuation lines
        elif "continuation" in desc_lower:
            return "BuyOrSell"

        else:
            return None  # Skip unmapped transactions


def _check_statement_completeness(pdf_files: List[Path]) -> None:
    """Check for missing statements in a date range.

    Extracts dates from filenames (format: YYYY-MM_Betterment_Statement.pdf)
    and identifies any missing months.
    """
    from datetime import datetime

    # Extract year-month from filenames
    date_pattern = re.compile(r"(\d{4})-(\d{2})_Betterment")
    statement_dates = []

    for pdf_file in pdf_files:
        match = date_pattern.search(pdf_file.name)
        if match:
            year = int(match.group(1))
            month = int(match.group(2))
            statement_dates.append((year, month))

    if not statement_dates:
        print(
            "⚠️  No Betterment statement files found with expected naming format (YYYY-MM_Betterment_Statement.pdf)\n"
        )
        return

    # Sort by date
    statement_dates.sort()

    # Find date range
    first_date = datetime(statement_dates[0][0], statement_dates[0][1], 1)
    last_date = datetime(statement_dates[-1][0], statement_dates[-1][1], 1)

    # Generate expected months (using simple month arithmetic instead of dateutil)
    expected_months = []
    current_year = first_date.year
    current_month = first_date.month

    while (current_year < last_date.year) or (
        current_year == last_date.year and current_month <= last_date.month
    ):
        expected_months.append((current_year, current_month))
        current_month += 1
        if current_month > 12:
            current_month = 1
            current_year += 1

    # Find missing months
    missing_months = []
    for expected in expected_months:
        if expected not in statement_dates:
            missing_months.append(expected)

    # Report findings
    print("Statement Coverage Analysis")
    print("-" * 80)
    print(
        f"  Date Range: {first_date.strftime('%B %Y')} to {last_date.strftime('%B %Y')}"
    )
    print(f"  Total Expected: {len(expected_months)} statements")
    print(f"  Found: {len(statement_dates)} statements")

    if missing_months:
        print(f"  ⚠️  Missing: {len(missing_months)} statements")
        print("\n  Missing Statements:")
        for year, month in missing_months:
            date_str = datetime(year, month, 1).strftime("%Y-%m (%B %Y)")
            print(f"    - {date_str}")
        print()
    else:
        print("  ✓ Complete: All statements present for this date range\n")


def process_betterment_statements(
    input_dir: Path, output_dir: Path, dry_run: bool = False, verbose: bool = False
):
    """Process all Betterment statements and generate Quicken CSV files."""

    print(f"\nScanning directory: {input_dir}")
    print("=" * 80)

    # Find all PDF files
    pdf_files = list(input_dir.glob("*.pdf"))
    print(f"Found {len(pdf_files)} PDF files\n")

    if not pdf_files:
        print("No PDF files found in the directory.")
        return

    # Check for statement completeness
    _check_statement_completeness(pdf_files)

    # Parse all statements
    statements = []
    failed_files = []

    print("Parsing statements...")
    for pdf_path in pdf_files:
        print(f"  Processing: {pdf_path.name}...", end=" ")
        statement = BettermentStatement(pdf_path)
        if statement.parse():
            statements.append(statement)
            if verbose:
                print(
                    f"✓ {statement.statement_period} (Roth: {len(statement.roth_transactions)}, Trad: {len(statement.traditional_transactions)})"
                )
            else:
                print(f"✓ {statement.statement_period}")
        else:
            failed_files.append(pdf_path.name)
            print("✗ Failed")

    print(f"\nSuccessfully parsed: {len(statements)}")
    print(f"Failed to parse: {len(failed_files)}")

    if failed_files:
        print("\nFailed files:")
        for fname in failed_files:
            print(f"  - {fname}")

    # Detect and remove duplicates
    print("\n" + "=" * 80)
    print("Detecting duplicates...")

    unique_statements = {}
    duplicates = []

    for statement in statements:
        key = statement.get_duplicate_key()
        if key in unique_statements:
            duplicates.append(statement.pdf_path.name)
            print(f"  Duplicate found: {statement.pdf_path.name} (period: {key})")
        else:
            unique_statements[key] = statement

    print(f"\nUnique statements: {len(unique_statements)}")
    print(f"Duplicates removed: {len(duplicates)}")

    # Organize files: rename with dates and move duplicates
    print("\n" + "=" * 80)
    print("Organizing files...")

    try:
        # Create duplicates subfolder
        duplicates_dir = input_dir / "duplicate_statements"

        if not dry_run:
            duplicates_dir.mkdir(exist_ok=True)

        # Track renamed and moved files
        renamed_count = 0
        moved_count = 0

        # First, move duplicates to subfolder
        if duplicates:
            print(f"\nMoving {len(duplicates)} duplicates to {duplicates_dir.name}/")

            for dup_name in duplicates:
                # Find the corresponding file path
                dup_path = input_dir / dup_name

                if dup_path.exists():
                    new_path = duplicates_dir / dup_name

                    if not dry_run:
                        try:
                            # Handle name collisions in duplicates folder
                            counter = 1
                            final_path = new_path
                            while final_path.exists():
                                stem = dup_path.stem
                                ext = dup_path.suffix
                                final_path = duplicates_dir / f"{stem}_{counter}{ext}"
                                counter += 1

                            dup_path.rename(final_path)
                            moved_count += 1
                            if moved_count <= 5:
                                print(f"  Moved: {dup_name}")
                        except Exception as e:
                            print(f"  ✗ Failed to move {dup_name}: {e}")
                    else:
                        print(f"  [DRY RUN] Would move: {dup_name}")
                        moved_count += 1

            if moved_count > 5 and not dry_run:
                print(f"  ... and {moved_count - 5} more files")

        # Then, rename unique statement files with dates
        print("\nRenaming statement files with dates...")

        for statement in unique_statements.values():
            old_path = statement.pdf_path
            old_name = old_path.name

            # Skip if already in date format
            if re.match(r"^\d{4}-\d{2}_", old_name):
                continue

            # Generate new filename: YYYY-MM_Betterment_Statement.pdf
            year_month = statement.statement_period  # e.g., "2025-12"
            new_name = f"{year_month}_Betterment_Statement.pdf"
            new_path = old_path.parent / new_name

            # Only rename if the name is different
            if old_name != new_name:
                if not dry_run:
                    try:
                        # If target exists, add a number suffix
                        counter = 1
                        final_path = new_path
                        while final_path.exists():
                            new_name = (
                                f"{year_month}_Betterment_Statement_{counter}.pdf"
                            )
                            final_path = old_path.parent / new_name
                            counter += 1

                        old_path.rename(final_path)
                        statement.pdf_path = (
                            final_path  # Update the path in the statement object
                        )
                        renamed_count += 1
                        if renamed_count <= 5:
                            print(f"  Renamed: {old_name} → {final_path.name}")
                    except Exception as e:
                        print(f"  ✗ Failed to rename {old_name}: {e}")
                else:
                    print(f"  [DRY RUN] Would rename: {old_name} → {new_name}")
                    renamed_count += 1

        if renamed_count > 5:
            print(f"  ... and {renamed_count - 5} more files")

        if not dry_run:
            print("\nFile organization complete:")
            print(f"  Renamed: {renamed_count} files")
            print(f"  Moved to duplicates: {moved_count} files")
        else:
            print(f"\n[DRY RUN] Would rename: {renamed_count} files")
            print(f"[DRY RUN] Would move: {moved_count} duplicates")

    except Exception as e:
        print(f"\n⚠ File organization failed: {e}")
        print("Continuing with CSV generation...")

    # Sort statements by period
    sorted_statements = sorted(
        unique_statements.values(), key=lambda s: s.statement_period
    )

    # Generate CSV files
    print("\n" + "=" * 80)
    print("Generating Quicken CSV files...")

    if dry_run:
        print("\n[DRY RUN MODE - No files will be created]")

    output_dir.mkdir(parents=True, exist_ok=True)

    roth_generator = QuickenCSVGenerator("Tony Betterment Roth IRA")
    traditional_generator = QuickenCSVGenerator(
        "Tony Betterment Traditional IRA XX5168"
    )

    generated_files = []
    skipped_periods = []

    for statement in sorted_statements:
        period = statement.statement_period

        # Generate Roth IRA CSV
        if statement.roth_transactions:
            roth_filename = f"Betterment_Roth_IRA_{period}.csv"
            roth_path = output_dir / roth_filename

            if not dry_run:
                if roth_generator.generate_csv(statement.roth_transactions, roth_path):
                    generated_files.append(roth_filename)
                    print(
                        f"  ✓ Created: {roth_filename} ({len(statement.roth_transactions)} transactions)"
                    )
            else:
                print(
                    f"  [DRY RUN] Would create: {roth_filename} ({len(statement.roth_transactions)} transactions)"
                )
        else:
            if not dry_run:
                print(f"  ⚠ Skipped: Betterment_Roth_IRA_{period}.csv (0 transactions)")
                skipped_periods.append(f"{period} (Roth IRA)")

        # Generate Traditional IRA CSV
        if statement.traditional_transactions:
            trad_filename = f"Betterment_Traditional_IRA_{period}.csv"
            trad_path = output_dir / trad_filename

            if not dry_run:
                if traditional_generator.generate_csv(
                    statement.traditional_transactions, trad_path
                ):
                    generated_files.append(trad_filename)
                    print(
                        f"  ✓ Created: {trad_filename} ({len(statement.traditional_transactions)} transactions)"
                    )
            else:
                print(
                    f"  [DRY RUN] Would create: {trad_filename} ({len(statement.traditional_transactions)} transactions)"
                )
        else:
            if not dry_run:
                print(
                    f"  ⚠ Skipped: Betterment_Traditional_IRA_{period}.csv (0 transactions)"
                )
                skipped_periods.append(f"{period} (Traditional IRA)")

    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total PDFs processed: {len(pdf_files)}")
    print(f"Successfully parsed: {len(statements)}")
    print(f"Duplicates removed: {len(duplicates)}")
    print(f"Unique statement periods: {len(unique_statements)}")

    if not dry_run:
        print(f"CSV files generated: {len(generated_files)}")
        print(f"Periods with no transactions: {len(skipped_periods)}")

        # Separate Roth and Traditional IRA skipped periods for better reporting
        roth_skipped = [p for p in skipped_periods if "(Roth IRA)" in p]
        trad_skipped = [p for p in skipped_periods if "(Traditional IRA)" in p]

        if roth_skipped:
            print(f"\n⚠ Roth IRA periods with no transactions: {len(roth_skipped)}")
            if len(roth_skipped) <= 10:
                for period in roth_skipped:
                    print(f"  - {period}")
            else:
                print(f"  First 10: {', '.join(roth_skipped[:10])}")

        if trad_skipped:
            print(
                f"\nℹ Traditional IRA periods with no transactions: {len(trad_skipped)}"
            )
            print(
                "  (This is expected if you didn't have a Traditional IRA during those periods)"
            )
            if len(trad_skipped) <= 10:
                for period in trad_skipped:
                    print(f"  - {period}")
            else:
                print(f"  First 10: {', '.join(trad_skipped[:10])}")

        print(f"\nOutput directory: {output_dir}")
        print("\nTo import into Quicken:")
        print("1. Open Quicken")
        print("2. Go to File → Import → CSV File")
        print("3. Select the appropriate CSV file")
        print("4. Choose the matching account")
        print("5. Complete the import")
    else:
        print("\n[DRY RUN COMPLETED - No files were created]")
        print("Run without --dry-run to generate actual CSV files")


def main():
    parser = argparse.ArgumentParser(
        description="Process Betterment statements and generate Quicken CSV files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python betterment_to_quicken.py
  python betterment_to_quicken.py --input-dir "G:\\My Drive\\finance\\investments\\Betterment"
  python betterment_to_quicken.py --dry-run
  python betterment_to_quicken.py --output-dir "./output"
  python betterment_to_quicken.py --verbose
        """,
    )

    parser.add_argument(
        "--input-dir",
        "-i",
        default=r"G:\My Drive\finance\investments\Betterment",
        help="Directory containing Betterment PDF statements",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        default="./betterment_quicken_csv",
        help="Output directory for CSV files",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without creating files",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show detailed transaction counts during parsing",
    )

    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)

    if not input_dir.exists():
        print(f"Error: Input directory does not exist: {input_dir}")
        return 1

    try:
        process_betterment_statements(input_dir, output_dir, args.dry_run, args.verbose)
        return 0
    except Exception as e:
        print(f"\nError: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
