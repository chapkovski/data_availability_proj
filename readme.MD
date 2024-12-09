# oTree Project: Data Availability Experiment (Zoican, Khapko, Chapkovski)

This repository serves as an umbrella for the **Data Availability Experiment** conducted by Zoican, Khapko, and Chapkovski. The project uses oTree as a wrapper around the experimental setup.

## Project Structure

- **oTree Project**: This repository acts as the main wrapper, orchestrating the backend logic and participant interactions.
- **Trading Platform (Vue)**: The actual trading platform, implemented in Vue.js, is managed as a submodule in the `front` directory.

## Setup Instructions

1. **Clone the Repository**:
   ```bash
   git clone <main-repo-url>
   cd <main-repo>
   git submodule update --init --recursive
   ```

2. **Set Up oTree**:
   Follow the standard oTree setup instructions in this directory.

3. **Set Up the Frontend Submodule**:
   Navigate to the `front` directory and follow the setup instructions for the Vue.js trading platform.

## Notes

This repository serves primarily as a structural and coordination layer for the experiment. The detailed implementation of the trading platform can be found in the `front` submodule.
