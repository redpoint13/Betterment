# Betterment to Quicken Converter

Convert Betterment PDF statements to Quicken-compatible CSV files for seamless import into Quicken desktop software.

## Features

- **Automated Processing**: Scans directory and processes all Betterment PDF statements
- **Completeness Check**: Identifies missing statements in your date range
- **Dual Account Support**: Handles both Roth IRA and Traditional IRA accounts
- **Accurate Conversions**: 
  - 8-decimal price precision to prevent penny-off issues
  - Proper handling of dividend payments and reinvestments
  - Correct processing of advisory fees, rebalances, and allocations
  - Support for both quarterly and monthly statement formats
- **Configurable Account Names**: Customize account names to match your Quicken setup
- **Dry Run Mode**: Preview what will be created before generating files

## Requirements

- Python 3.6 or higher
- pypdf library

## Installation

1. Clone this repository:
```bash
git clone https://github.com/yourusername/betterment-to-quicken.git
cd betterment-to-quicken
```

2. Install required dependency:
```bash
pip install pypdf
```

## Usage

### Basic Usage

Process statements in the current directory:
```bash
python betterment_to_quicken.py
```

### Specify Input Directory

```bash
python betterment_to_quicken.py --input-dir "/path/to/betterment/statements"
```

### Custom Account Names

Match your Quicken account names:
```bash
python betterment_to_quicken.py \
  --roth-account-name "My Roth IRA" \
  --traditional-account-name "My Traditional IRA"
```

### Preview Mode (Dry Run)

See what will be created without generating files:
```bash
python betterment_to_quicken.py --dry-run
```

### Verbose Output

Show detailed transaction counts:
```bash
python betterment_to_quicken.py --verbose
```

## Command-Line Options

```
--input-dir, -i          Directory containing Betterment PDF statements (default: current directory)
--output-dir, -o         Output directory for CSV files (default: ./betterment_quicken_csv)
--roth-account-name      Account name for Roth IRA transactions (default: "Betterment Roth IRA")
--traditional-account-name  Account name for Traditional IRA (default: "Betterment Traditional IRA")
--dry-run                Show what would be done without creating files
--verbose, -v            Show detailed transaction counts during parsing
```

## Statement Requirements

- **File Format**: PDF statements from Betterment
- **Naming Convention**: `YYYY-MM_Betterment_Statement.pdf` (e.g., `2024-12_Betterment_Statement.pdf`)
- **Supported Periods**: Quarterly and monthly statements from 2015 onwards

## Importing into Quicken

1. Run the converter to generate CSV files
2. Open Quicken
3. Go to **File → Import → CSV File**
4. Select the appropriate CSV file (Roth IRA or Traditional IRA)
5. Choose the matching account in Quicken
6. Review and complete the import

## What Gets Converted

The converter handles all transaction types found in Betterment statements:

- ✅ Dividend payments (cash and reinvested)
- ✅ Deposits and withdrawals
- ✅ Buy and sell transactions
- ✅ Portfolio rebalances
- ✅ Asset allocation changes
- ✅ Advisory fees (converted to proper expense tracking)
- ✅ Continuation transactions (multi-line transactions in PDFs)

## Output Format

CSV files follow Quicken's import format with these columns:
- Action (Div, Bought, Sold, Deposit, Withdraw, MiscExp)
- Date
- Account Name
- Security Name
- Symbol
- Shares
- Price
- Amount
- Commission
- Number
- Payee
- Memo
- Category (for advisory fees)

## Known Limitations

- Requires PDF statements (not CSV exports from Betterment website)
- Statement PDFs must be text-based (not scanned images)
- Account numbers are not included in CSV output (Quicken matches by account name)

## Troubleshooting

### "No PDF files found"
- Ensure PDFs are in the specified input directory
- Check file naming matches expected format

### "Failed to parse statement"
- Verify PDF is not password-protected
- Ensure PDF is text-based, not a scanned image
- Check that PDF is a Betterment statement (not another document)

### Penny-off issues in Quicken
- The converter uses 8-decimal price precision and 2-decimal amount formatting
- If issues persist, check Quicken's calculation settings

### Missing transactions
- Run with `--verbose` to see transaction counts
- Check the Statement Coverage Analysis for missing statement files
- Verify the PDF contains the expected account type (Roth vs Traditional)

## Statement Coverage Analysis

When you run the converter, it automatically checks for missing statements:

```
Statement Coverage Analysis
--------------------------------------------------------------------------------
  Date Range: December 2015 to December 2024
  Total Expected: 109 statements
  Found: 106 statements
  ⚠️  Missing: 3 statements

  Missing Statements:
    - 2020-03 (March 2020)
    - 2020-04 (April 2020)
    - 2020-05 (May 2020)
```

This helps ensure you have complete data for accurate reconciliation.

## Configuration

The script includes several configuration constants at the top that can be adjusted:

```python
# Price precision (number of decimal places for share prices)
PRICE_DECIMAL_PLACES = 8

# Advisory fee action type: "MiscExp" or "Withdraw"
ADVISORY_FEE_ACTION = "MiscExp"  # Default: Miscellaneous Expense
```

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

### Areas for Contribution

- Support for additional statement formats
- Enhanced error handling
- Additional output formats (other financial software)
- Automated testing suite
- Better documentation

## Disclaimer

**IMPORTANT**: This tool is provided as-is for informational purposes. Users are responsible for verifying the accuracy of all converted data before importing into financial software. Always keep your original Betterment statements as your source of truth.

This software is not affiliated with, endorsed by, or sponsored by Betterment LLC or Quicken Inc.

## License

This project is licensed under the GNU General Public License v3.0 - see the [LICENSE](LICENSE) file for details.

## Version History

### v1.0.0 (2025)
- Initial release
- Support for quarterly and monthly statements
- Roth IRA and Traditional IRA account processing
- Advisory fee handling
- Dividend payment and reinvestment processing
- Statement completeness checking
- Configurable account names

## Support

For issues, questions, or contributions, please open an issue on GitHub.

## Acknowledgments

Developed to solve the challenge of importing Betterment investment data into Quicken desktop software for comprehensive financial tracking and tax reporting.
