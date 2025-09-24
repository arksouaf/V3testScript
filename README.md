# Uniswap V3 Test Scripts

This project contains Python scripts for interacting with Uniswap V3 protocols, including ERC20 token deployment, pool creation, and liquidity management.

## 📋 Prerequisites

- Python 3.8 or higher
- Web3.py library
- A blockchain RPC endpoint (Ethereum mainnet, testnet, or local)
- A wallet with private key and sufficient ETH for gas fees

## 🚀 Installation

1. **Clone or download the project**
   ```bash
   cd V3testScript
   ```

2. **Create a virtual environment (recommended)**
   ```bash
   python -m venv .venv
   ```

3. **Activate the virtual environment**
   - **Windows (PowerShell):**
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **Windows (Command Prompt):**
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - **macOS/Linux:**
     ```bash
     source .venv/bin/activate
     ```

4. **Install required dependencies**
   ```bash
   pip install web3 python-dotenv
   ```

## ⚙️ Configuration

1. **Create your environment file**
   ```bash
   cp .env.example .env
   ```

2. **Edit the `.env` file with your configuration:**
   ```env
   UNISWAP_V3_ROUTER_ADDRESS=0x87CC0DA3ACDB51eeF698d51029a1b8B885d3927D
   UNISWAP_V3_FACTORY_ADDRESS=0xee06Df281E3FAa2C01faB726eE466f417dFcdCF1
   UNISWAP_V3_POSITION_MANAGER_ADDRESS=0x3881967fF2cb9cB988F0323f7715ff17B19CfaC6
   RPC_URL=https://preseed-testnet-1.roburna.com
   PRIVATE_KEY=your-private-key-here
   ```

   **Note:** The addresses above are for Roburna testnet. Update them for your target network.

## 📄 Scripts Overview

### 1. `deploy_random_erc20.py`
**Purpose:** Deploys a random ERC20 token for testing purposes.

**Features:**
- Generates random token name and symbol
- Deploys ERC20 contract with initial supply
- Outputs contract address and transaction hash

**Usage:**
```bash
python deploy_random_erc20.py
```

**What it does:**
- Creates a new ERC20 token with random metadata
- Sets initial supply to 1,000,000 tokens
- Deploys to the configured network
- Displays deployment information

---

### 2. `uniswap_v3_client.py`
**Purpose:** Comprehensive Uniswap V3 interaction client with multicall functionality.

**Features:**
- Pool creation and initialization
- Position management (mint, burn, collect fees)
- Multicall transactions for batch operations
- Token swapping functionality

**Usage:**
```bash
python uniswap_v3_client.py
```

**Key Functions:**
- `prepare_multicall_data()`: Creates batch transaction data
- `create_pool_and_add_liquidity()`: One-stop pool creation and liquidity addition
- Pool info retrieval and management

---

### 3. `uniswap_v3_add_liquidity_sample.py`
**Purpose:** Simplified script for creating pools and adding liquidity with a specific token.

**Features:**
- Creates Uniswap V3 pool if it doesn't exist
- Initializes pool with custom price
- Adds liquidity to the pool
- Comprehensive logging for debugging

**Usage:**
```bash
python uniswap_v3_add_liquidity_sample.py
```

**Configuration:**
- Edit the `TOKEN_ADDRESS` variable in the script to use your desired token
- The script pairs your token with WETH
- Uses 0.05% fee tier by default
- Adds up to 0.001 ETH worth of liquidity

**Process:**
1. Checks if pool exists between your token and WETH
2. Creates pool if it doesn't exist
3. Initializes pool with starting price
4. Approves both tokens for position manager
5. Mints liquidity position

## 🔧 Common Issues & Troubleshooting

### Gas Estimation Errors
If you see "Gas estimation errored" or "missing revert data":
- Check that your wallet has sufficient token balance
- Verify token approvals are set correctly
- Ensure pool is properly initialized
- Check that tick ranges are valid

### Transaction Reverts
- **Pool already initialized:** The script will skip initialization automatically
- **Insufficient allowance:** Make sure both tokens are approved for the position manager
- **Invalid tick range:** The script uses proper tick spacing calculations

### Network Issues
- Verify your RPC endpoint is working
- Check that you're using the correct contract addresses for your network
- Ensure your private key has sufficient ETH for gas fees

## 📊 Monitoring Transactions

All scripts provide detailed logging including:
- Transaction hashes for verification
- Gas estimates and usage
- Token balances and approvals
- Pool information and tick data

You can monitor transactions on:
- **Ethereum Mainnet:** [Etherscan](https://etherscan.io)
- **Polygon:** [PolygonScan](https://polygonscan.com)
- **Arbitrum:** [Arbiscan](https://arbiscan.io)

## 🛡️ Security Notes

- Never commit your `.env` file to version control
- Keep your private keys secure and never share them
- Test on testnets before using mainnet
- Start with small amounts when testing
- Always verify contract addresses for your target network

## 📚 Additional Resources

- [Uniswap V3 Documentation](https://docs.uniswap.org/contracts/v3/overview)
- [Web3.py Documentation](https://web3py.readthedocs.io/)
- [Ethereum Gas Tracker](https://etherscan.io/gastracker)

## 🤝 Support

If you encounter issues:
1. Check the logs for detailed error messages
2. Verify your environment configuration
3. Ensure sufficient token balances and ETH for gas
4. Test with smaller amounts first

---

**Happy DeFi building! 🚀**