# Contributing to Betterment to Quicken Converter

Thank you for your interest in contributing! This document provides guidelines for contributing to this project.

## How to Contribute

### Reporting Issues

If you encounter a bug or have a feature request:

1. Check if the issue already exists in the [Issues](https://github.com/yourusername/betterment-to-quicken/issues) section
2. If not, create a new issue with:
   - Clear, descriptive title
   - Detailed description of the problem or feature request
   - Steps to reproduce (for bugs)
   - Expected vs actual behavior
   - Statement format/date if relevant (without sharing personal data)
   - Python version and OS

### Submitting Changes

1. **Fork the repository**
2. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```
3. **Make your changes**
   - Write clear, commented code
   - Follow existing code style
   - Test your changes thoroughly
4. **Commit with clear messages**
   ```bash
   git commit -m "Add feature: description of what was added"
   ```
5. **Push to your fork**
   ```bash
   git push origin feature/your-feature-name
   ```
6. **Open a Pull Request**
   - Describe what changes you made and why
   - Reference any related issues

## Development Guidelines

### Code Style

- Follow PEP 8 style guidelines
- Use type hints where appropriate
- Write docstrings for functions and classes
- Keep functions focused and modular
- Use descriptive variable names

### Testing

- Test with multiple statement formats (quarterly and monthly)
- Verify output CSV imports correctly into Quicken
- Check edge cases (zero transactions, missing data, etc.)
- Test with different date ranges

### Privacy Considerations

- **Never commit personal financial data**
- **Never include account numbers** in examples or test files
- Use anonymized/dummy data for examples
- Add `*.pdf` to .gitignore to prevent accidental commits

## Areas for Contribution

We welcome contributions in these areas:

### High Priority
- Automated test suite with anonymized test data
- Support for additional statement formats/periods
- Enhanced error handling and recovery
- Performance improvements for large statement batches

### Medium Priority
- Export to other financial software formats
- GUI interface option
- Better logging and debugging output
- Statement validation and repair tools

### Documentation
- Additional usage examples
- Troubleshooting guide expansion
- FAQ section
- Video tutorials

## Code of Conduct

### Our Standards

- Be respectful and inclusive
- Accept constructive criticism gracefully
- Focus on what's best for the community
- Show empathy towards other contributors

### Unacceptable Behavior

- Harassment or discriminatory language
- Trolling or inflammatory comments
- Publishing others' private information
- Other unprofessional conduct

## Questions?

If you have questions about contributing, please open an issue with the "question" label.

## License

By contributing to this project, you agree that your contributions will be licensed under the GNU General Public License v3.0.
