import os
import math
import time
from web3 import Web3
import logging

# --- Setup ---

from dotenv import load_dotenv
load_dotenv()

RPC_URL = os.getenv("RPC_URL")
PRIVATE_KEY = os.getenv("PRIVATE_KEY")
TOKEN_ADDRESS = "0xE35c4ecc6b98C47891128384397045F191Dd3A32"
WETH_ADDRESS = "0x0C6eF4f55f315C524C590572625d733491DC0921"  # Mainnet WETH
FEE_TIER = 500  # 0.05%
INITIAL_PRICE = 2000  # Example: 1 TOKEN = 2000 ETH
POSITION_MANAGER_ADDRESS = os.getenv("UNISWAP_V3_POSITION_MANAGER_ADDRESS")
FACTORY_ADDRESS = os.getenv("UNISWAP_V3_FACTORY_ADDRESS")

# Load ABIs

def load_abi(filename):
    with open(filename, "r") as f:
        return f.read()

POSITION_MANAGER_ABI = load_abi("uniswap_v3_position_manager_abi.json")
FACTORY_ABI = load_abi("uniswap_v3_factory_abi.json")
POOL_ABI = load_abi("uniswap_v3_pool_abi.json")
ERC20_ABI = [
    {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"},
    {"constant": False, "inputs": [{"name": "_spender", "type": "address"}, {"name": "_value", "type": "uint256"}], "name": "approve", "outputs": [{"name": "", "type": "bool"}], "type": "function"},
    {"constant": True, "inputs": [{"name": "_owner", "type": "address"}], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "type": "function"},
]

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

logger.info(f"Connecting to RPC: {RPC_URL}")
web3 = Web3(Web3.HTTPProvider(RPC_URL))
account = web3.eth.account.from_key(PRIVATE_KEY)
logger.info(f"Using account: {account.address}")

# --- Step 1: Create Pool if Needed ---
logger.info("Step 1: Checking if pool exists...")
factory = web3.eth.contract(address=FACTORY_ADDRESS, abi=FACTORY_ABI)
token0, token1 = (TOKEN_ADDRESS, WETH_ADDRESS) if int(TOKEN_ADDRESS, 16) < int(WETH_ADDRESS, 16) else (WETH_ADDRESS, TOKEN_ADDRESS)
logger.info(f"Token0: {token0}, Token1: {token1}, Fee Tier: {FEE_TIER}")
pool_address = factory.functions.getPool(token0, token1, FEE_TIER).call()
if pool_address == "0x0000000000000000000000000000000000000000":
    logger.info("Pool does not exist. Creating pool...")
    create_pool_tx = factory.functions.createPool(token0, token1, FEE_TIER).build_transaction({
        "from": account.address,
        "nonce": web3.eth.get_transaction_count(account.address),
        "gas": 5000000,
        "gasPrice": web3.eth.gas_price,
    })
    signed_create = web3.eth.account.sign_transaction(create_pool_tx, PRIVATE_KEY)
    tx_hash = web3.eth.send_raw_transaction(signed_create.rawTransaction)
    receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
    logger.info(f"Pool created. Tx hash: {receipt.transactionHash.hex()}")
    pool_address = factory.functions.getPool(token0, token1, FEE_TIER).call()
else:
    logger.info(f"Pool already exists at: {pool_address}")

# --- Step 2: Initialize Pool ---
logger.info("Step 2: Initializing pool...")
pool = web3.eth.contract(address=pool_address, abi=POOL_ABI)
token0_contract = web3.eth.contract(address=token0, abi=ERC20_ABI)
token1_contract = web3.eth.contract(address=token1, abi=ERC20_ABI)
token0_decimals = token0_contract.functions.decimals().call()
token1_decimals = token1_contract.functions.decimals().call()
logger.info(f"Token0 decimals: {token0_decimals}, Token1 decimals: {token1_decimals}")
adjusted_price = INITIAL_PRICE * (10 ** (token1_decimals - token0_decimals))
sqrt_price = math.sqrt(adjusted_price)
sqrt_price_x96 = int(sqrt_price * (1 << 96))
logger.info(f"Calculated sqrtPriceX96: {sqrt_price_x96}")

slot0 = pool.functions.slot0().call()
if slot0[0] == 0:
    logger.info(f"Pool not initialized. Initializing with sqrtPriceX96: {sqrt_price_x96}")
    initialize_tx = pool.functions.initialize(sqrt_price_x96).build_transaction({
        "from": account.address,
        "nonce": web3.eth.get_transaction_count(account.address),
        "gas": 2000000,
        "gasPrice": web3.eth.gas_price,
    })
    signed_init = web3.eth.account.sign_transaction(initialize_tx, PRIVATE_KEY)
    tx_hash = web3.eth.send_raw_transaction(signed_init.rawTransaction)
    receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
    logger.info(f"Pool initialized. Tx hash: {receipt.transactionHash.hex()}")
else:
    logger.info(f"Pool already initialized. sqrtPriceX96: {slot0[0]}")

# --- Step 3: Approve Position Manager ---
logger.info("Step 3: Approving position manager to spend tokens...")
# Approve both token0 and token1
erc20_token0 = web3.eth.contract(address=token0, abi=ERC20_ABI)
erc20_token1 = web3.eth.contract(address=token1, abi=ERC20_ABI)
amount_token0 = int(0.001 * 10 ** token0_decimals)
amount_token1 = int(0.001 * 10 ** token1_decimals)
logger.info(f"Approving {POSITION_MANAGER_ADDRESS} to spend {amount_token0} of token0 {token0}")
approve_tx0 = erc20_token0.functions.approve(POSITION_MANAGER_ADDRESS, amount_token0).build_transaction({
    "from": account.address,
    "nonce": web3.eth.get_transaction_count(account.address),
    "gas": 100000,
    "gasPrice": web3.eth.gas_price,
})
signed_approve0 = web3.eth.account.sign_transaction(approve_tx0, PRIVATE_KEY)
tx_hash0 = web3.eth.send_raw_transaction(signed_approve0.rawTransaction)
receipt0 = web3.eth.wait_for_transaction_receipt(tx_hash0)
logger.info(f"Token0 approved. Tx hash: {receipt0.transactionHash.hex()}")

logger.info(f"Approving {POSITION_MANAGER_ADDRESS} to spend {amount_token1} of token1 {token1}")
approve_tx1 = erc20_token1.functions.approve(POSITION_MANAGER_ADDRESS, amount_token1).build_transaction({
    "from": account.address,
    "nonce": web3.eth.get_transaction_count(account.address),
    "gas": 100000,
    "gasPrice": web3.eth.gas_price,
})
signed_approve1 = web3.eth.account.sign_transaction(approve_tx1, PRIVATE_KEY)
tx_hash1 = web3.eth.send_raw_transaction(signed_approve1.rawTransaction)
receipt1 = web3.eth.wait_for_transaction_receipt(tx_hash1)
logger.info(f"Token1 approved. Tx hash: {receipt1.transactionHash.hex()}")

# --- Step 4: Mint Position (Add Liquidity) ---
logger.info("Step 4: Minting position (adding liquidity)...")
position_manager = web3.eth.contract(address=POSITION_MANAGER_ADDRESS, abi=POSITION_MANAGER_ABI)
slot0 = pool.functions.slot0().call()
tick_spacing = pool.functions.tickSpacing().call()
current_tick = slot0[1]
logger.info(f"Current tick: {current_tick}, Tick spacing: {tick_spacing}")

def nearest_usable_tick(tick, tick_spacing):
    return (tick // tick_spacing) * tick_spacing

tick_lower = nearest_usable_tick(current_tick, tick_spacing) - tick_spacing * 2
tick_upper = nearest_usable_tick(current_tick, tick_spacing) + tick_spacing * 2
deadline = int(time.time()) + 1200
logger.info(f"Mint params: tickLower={tick_lower}, tickUpper={tick_upper}, amount0Desired={amount_token0}, amount1Desired={amount_token1}, deadline={deadline}")

mint_params = {
    "token0": token0,
    "token1": token1,
    "fee": FEE_TIER,
    "tickLower": tick_lower,
    "tickUpper": tick_upper,
    "amount0Desired": amount_token0,
    "amount1Desired": amount_token1,
    "amount0Min": 0,
    "amount1Min": 0,
    "recipient": account.address,
    "deadline": deadline,
}
logger.info(f"Sending mint transaction...")
try:
    gas_estimate = position_manager.functions.mint(mint_params).estimate_gas({
        "from": account.address
    })
    logger.info(f"Estimated gas for mint: {gas_estimate}")
except Exception as e:
    logger.error(f"Gas estimation for mint failed: {e}")
    gas_estimate = 500000  # fallback value

mint_tx = position_manager.functions.mint(mint_params).build_transaction({
    "from": account.address,
    "nonce": web3.eth.get_transaction_count(account.address),
    "gas": gas_estimate,
    "gasPrice": web3.eth.gas_price,
    # Remove value if not strictly needed for both tokens
})
signed_mint = web3.eth.account.sign_transaction(mint_tx, PRIVATE_KEY)
tx_hash = web3.eth.send_raw_transaction(signed_mint.rawTransaction)
receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
logger.info(f"Liquidity added. Tx hash: {receipt.transactionHash.hex()}")
