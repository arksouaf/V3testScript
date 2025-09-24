
import json
from web3 import Web3
import os
try:
    from web3.middleware.geth_poa import geth_poa_middleware
except ImportError:
    from web3.middleware import geth_poa_middleware

# Load ABIs from external JSON files
def load_abi(filename):
    with open(filename, 'r') as f:
        return json.load(f)

def prepare_multicall_data(token0_address, token1_address, fee, sqrt_price_x96, tick_lower, tick_upper, amount0_desired, amount1_desired, recipient, deadline, web3=None, abi_path=None):
    """
    Constructs multicall data for Uniswap V3 NonfungiblePositionManager.
    Returns encoded multicall data for createAndInitializePoolIfNecessary, mint, refundETH.
    """
    import os, json
    if abi_path is None:
        abi_path = os.path.join(os.path.dirname(__file__), 'uniswap_v3_position_manager_abi.json')
    with open(abi_path, 'r') as f:
        position_manager_abi = json.load(f)
    if web3 is None:
        from web3 import Web3
        web3 = Web3()
    # Ensure token ordering
    if int(token0_address, 16) > int(token1_address, 16):
        token0_address, token1_address = token1_address, token0_address
    contract = web3.eth.contract(abi=position_manager_abi)
    # Encode createAndInitializePoolIfNecessary
    create_init_data = contract.encodeABI(
        fn_name='createAndInitializePoolIfNecessary',
        args=[token0_address, token1_address, fee, sqrt_price_x96]
    )
    # Prepare mint params
    mint_params = {
        'token0': token0_address,
        'token1': token1_address,
        'fee': fee,
        'tickLower': tick_lower,
        'tickUpper': tick_upper,
        'amount0Desired': amount0_desired,
        'amount1Desired': amount1_desired,
        'amount0Min': 0,
        'amount1Min': 0,
        'recipient': recipient,
        'deadline': deadline
    }
    mint_data = contract.encodeABI(
        fn_name='mint',
        args=[mint_params]
    )
    # Encode refundETH
    refund_data = contract.encodeABI(
        fn_name='refundETH',
        args=[]
    )
    # Multicall expects an array of bytes
    multicall_data = contract.encodeABI(
        fn_name='multicall',
        args=[[create_init_data, mint_data, refund_data]]
    )
    return multicall_data

ROUTER_ABI = load_abi(os.path.join(os.path.dirname(__file__), 'uniswap_v3_router_abi.json'))
FACTORY_ABI = load_abi(os.path.join(os.path.dirname(__file__), 'uniswap_v3_factory_abi.json'))


class UniswapV3Client:
    def __init__(self, rpc_url, private_key=None):
        # Load addresses from environment variables (with mainnet defaults)
        self.UNISWAP_V3_ROUTER_ADDRESS = os.getenv('UNISWAP_V3_ROUTER_ADDRESS', '0x39F3d82596E21DE83420f4c2B26BbA54ED2A45ac')
        self.UNISWAP_V3_FACTORY_ADDRESS = os.getenv('UNISWAP_V3_FACTORY_ADDRESS', '0xe5DdA5DE35daFa6B38A6Bd93A17483Db1d1999D0')

        self.web3 = Web3(Web3.HTTPProvider(rpc_url))
        self.web3.middleware_onion.inject(geth_poa_middleware, layer=0)
        self.router = self.web3.eth.contract(address=self.UNISWAP_V3_ROUTER_ADDRESS, abi=ROUTER_ABI)
        self.factory = self.web3.eth.contract(address=self.UNISWAP_V3_FACTORY_ADDRESS, abi=FACTORY_ABI)
        self.private_key = private_key
        if private_key:
            # web3.py v6+ uses from_key instead of privateKeyToAccount
            self.account = self.web3.eth.account.from_key(private_key)
        else:
            self.account = None

    def get_pool(self, tokenA, tokenB, fee):
        return self.factory.functions.getPool(tokenA, tokenB, fee).call()

    def create_pool_with_eth(self, token, fee, weth_address=None):
        """
        Always creates a pool with WETH and the specified token.
        If token is WETH, raises an error.
        """
        if not self.account:
            raise Exception('Private key required to create pool')
        if weth_address is None:
            # Try to get WETH address from router contract
            weth_address = self.router.functions.WETH9().call()
        if token.lower() == weth_address.lower():
            raise Exception('Token cannot be WETH itself. Use another token.')
        # Sort tokens as per Uniswap convention (token0 < token1)
        token0, token1 = (token, weth_address) if int(token, 16) < int(weth_address, 16) else (weth_address, token)
        tx = self.factory.functions.createPool(token0, token1, fee).build_transaction({
            'from': self.account.address,
            'nonce': self.web3.eth.get_transaction_count(self.account.address),
        })
        signed = self.web3.eth.account.sign_transaction(tx, self.private_key)
        tx_hash = self.web3.eth.send_raw_transaction(signed.rawTransaction)
        return tx_hash.hex()

    def exact_input_single(self, token_in, token_out, fee, recipient, amount_in, amount_out_minimum, deadline, sqrt_price_limit_x96=0):
        if not self.account:
            raise Exception('Private key required to swap')
        params = {
            'tokenIn': token_in,
            'tokenOut': token_out,
            'fee': fee,
            'recipient': recipient,
            'deadline': deadline,
            'amountIn': amount_in,
            'amountOutMinimum': amount_out_minimum,
            'sqrtPriceLimitX96': sqrt_price_limit_x96
        }
        tx = self.router.functions.exactInputSingle(params).build_transaction({
            'from': self.account.address,
            'nonce': self.web3.eth.get_transaction_count(self.account.address),
            'value': 0
        })
        signed = self.web3.eth.account.sign_transaction(tx, self.private_key)
        tx_hash = self.web3.eth.send_raw_transaction(signed.rawTransaction)
        return tx_hash.hex()

    # Add more methods as needed for other router/factory functions


# Example usage
if __name__ == '__main__':
    import time
    import logging
    from dotenv import load_dotenv
    load_dotenv()
    import pathlib
    logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s: %(message)s')
    logger = logging.getLogger(__name__)

    # Debug: Print working directory and .env file existence
    logger.info(f'Current working directory: {os.getcwd()}')
    env_path = pathlib.Path('.env').resolve()
    logger.info(f'.env file exists: {env_path.exists()} at {env_path}')
    logger.info(f'os.environ["RPC_URL"]: {os.environ.get("RPC_URL")!r}')
    logger.info(f'os.environ["PRIVATE_KEY"]: {os.environ.get("PRIVATE_KEY")!r}')


    logger.info('Loading environment variables and initializing UniswapV3Client...')
    RPC_URL = os.getenv('RPC_URL', 'https://mainnet.infura.io/v3/YOUR_INFURA_KEY')
    PRIVATE_KEY = os.getenv('PRIVATE_KEY')
    client = UniswapV3Client(RPC_URL, PRIVATE_KEY)
    logger.info(f'os.getenv("RPC_URL"): {RPC_URL!r}')
    logger.info(f'os.getenv("PRIVATE_KEY"): {PRIVATE_KEY!r}')
    logger.info(f'Uniswap V3 Router Address: {client.UNISWAP_V3_ROUTER_ADDRESS}')
    logger.info(f'Uniswap V3 Factory Address: {client.UNISWAP_V3_FACTORY_ADDRESS}')

    # 1. Deploy a new ERC20 token using deploy_random_erc20.py as a module
    import deploy_random_erc20
    web3 = client.web3
    initial_supply = 1000000 * 10**18
    logger.info('Deploying a new random ERC20 token...')
    # Always use the provided token address for pool creation and liquidity
    token_address = '0xE35c4ecc6b98C47891128384397045F191Dd3A32'
    logger.info(f'Using fixed token address for pool/liquidity: {token_address}')
    # ERC20 ABI and contract instance for approvals
    ERC20_ABI = [
        {"constant": False, "inputs": [
            {"name": "_spender", "type": "address"},
            {"name": "_value", "type": "uint256"}
        ], "name": "approve", "outputs": [{"name": "", "type": "bool"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"}
        ], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "type": "function"},
        {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"},
            {"name": "_spender", "type": "address"}
        ], "name": "allowance", "outputs": [{"name": "remaining", "type": "uint256"}], "type": "function"}
    ]
    erc20 = web3.eth.contract(address=token_address, abi=ERC20_ABI)
    # --- Step 1: Create and initialize Uniswap V3 pool ---
    # Load ABIs
    FACTORY_ABI = load_abi(os.path.join(os.path.dirname(__file__), 'uniswap_v3_factory_abi.json'))
    POOL_ABI = load_abi(os.path.join(os.path.dirname(__file__), 'uniswap_v3_pool_abi.json'))
    # Addresses
    FACTORY_ADDRESS = os.getenv('UNISWAP_V3_FACTORY_ADDRESS', '0xee06Df281E3FAa2C01faB726eE466f417dFcdCF1')
    POSITION_MANAGER_ADDRESS = os.getenv('UNISWAP_V3_POSITION_MANAGER_ADDRESS', '0xc8D0296501A9995117806a978Fd581E2c7DfB18E')
    USDT_ADDRESS = '0x204ad0d17E3535F0cf34755281FCB59b60613e64'
    # Fee tier and initial price
    FEE_TIER = 500
    INITIAL_PRICE = 2000
    # Ensure token0 < token1
    token0, token1 = (token_address, USDT_ADDRESS) if int(token_address, 16) < int(USDT_ADDRESS, 16) else (USDT_ADDRESS, token_address)
    # Get factory contract
    factory = web3.eth.contract(address=FACTORY_ADDRESS, abi=FACTORY_ABI)
    # Check if pool exists
    pool_address = factory.functions.getPool(token0, token1, FEE_TIER).call()
    if pool_address == '0x0000000000000000000000000000000000000000':
        logger.info('Pool does not exist. Creating pool...')
        create_pool_tx = factory.functions.createPool(token0, token1, FEE_TIER).build_transaction({
            'from': client.account.address,
            'nonce': web3.eth.get_transaction_count(client.account.address),
            'gas': 5000000,
            'gasPrice': web3.eth.gas_price
        })
        signed_create = web3.eth.account.sign_transaction(create_pool_tx, PRIVATE_KEY)
        tx_hash = web3.eth.send_raw_transaction(signed_create.rawTransaction)
        receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
        logger.info(f'Pool created: {receipt.transactionHash.hex()}')
        pool_address = factory.functions.getPool(token0, token1, FEE_TIER).call()
        logger.info(f'Pool address: {pool_address}')
    # Initialize pool
    pool = web3.eth.contract(address=pool_address, abi=POOL_ABI)
    # Get decimals
    ERC20_DECIMALS_ABI = [
        {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"}
    ]
    token0_contract = web3.eth.contract(address=token0, abi=ERC20_DECIMALS_ABI)
    token1_contract = web3.eth.contract(address=token1, abi=ERC20_DECIMALS_ABI)
    token0_decimals = token0_contract.functions.decimals().call()
    token1_decimals = token1_contract.functions.decimals().call()
    # Calculate sqrtPriceX96
    import math
    adjusted_price = INITIAL_PRICE * (10 ** (token1_decimals - token0_decimals))
    sqrt_price = math.sqrt(adjusted_price)
    sqrt_price_x96 = int(sqrt_price * (1 << 96))
    logger.info(f'Initializing pool with sqrtPriceX96: {sqrt_price_x96}')
    initialize_tx = pool.functions.initialize(sqrt_price_x96).build_transaction({
        'from': client.account.address,
        'nonce': web3.eth.get_transaction_count(client.account.address),
        'gas': 2000000,
        'gasPrice': web3.eth.gas_price
    })
    signed_init = web3.eth.account.sign_transaction(initialize_tx, PRIVATE_KEY)
    tx_hash = web3.eth.send_raw_transaction(signed_init.rawTransaction)
    receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
    logger.info(f'Pool initialized: {receipt.transactionHash.hex()}')

    # --- Step 2: Approve tokens for Position Manager ---
    max_approval = 2**256 - 1
    # Approve USDT
    USDT_ABI = [
        {"constant": False, "inputs": [
            {"name": "_spender", "type": "address"},
            {"name": "_value", "type": "uint256"}
        ], "name": "approve", "outputs": [{"name": "", "type": "bool"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"}
        ], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "type": "function"},
        {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"},
            {"name": "_spender", "type": "address"}
        ], "name": "allowance", "outputs": [{"name": "remaining", "type": "uint256"}], "type": "function"}
    ]
    usdt_contract = web3.eth.contract(address=USDT_ADDRESS, abi=USDT_ABI)
    current_usdt_allowance = usdt_contract.functions.allowance(client.account.address, POSITION_MANAGER_ADDRESS).call()
    logger.info(f'Current USDT allowance: {current_usdt_allowance}')
    if current_usdt_allowance < max_approval:
        approve_usdt_tx = usdt_contract.functions.approve(POSITION_MANAGER_ADDRESS, max_approval).build_transaction({
            'from': client.account.address,
            'nonce': web3.eth.get_transaction_count(client.account.address),
            'gas': 100000,
            'gasPrice': web3.eth.gas_price
        })
        signed_usdt_approve = web3.eth.account.sign_transaction(approve_usdt_tx, PRIVATE_KEY)
        tx_hash = web3.eth.send_raw_transaction(signed_usdt_approve.rawTransaction)
        receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
        logger.info(f'USDT approval tx: {receipt.transactionHash.hex()}')
    else:
        logger.info('USDT allowance sufficient, skipping approval.')
    # Approve new token
    current_token_allowance = erc20.functions.allowance(client.account.address, POSITION_MANAGER_ADDRESS).call()
    logger.info(f'Current token allowance: {current_token_allowance}')
    if current_token_allowance < max_approval:
        approve_token_tx = erc20.functions.approve(POSITION_MANAGER_ADDRESS, max_approval).build_transaction({
            'from': client.account.address,
            'nonce': web3.eth.get_transaction_count(client.account.address),
            'gas': 100000,
            'gasPrice': web3.eth.gas_price
        })
        signed_token_approve = web3.eth.account.sign_transaction(approve_token_tx, PRIVATE_KEY)
        tx_hash = web3.eth.send_raw_transaction(signed_token_approve.rawTransaction)
        receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
        logger.info(f'Token approval tx: {receipt.transactionHash.hex()}')
    else:
        logger.info('Token allowance sufficient, skipping approval.')

    # --- Step 3: Add liquidity ---
    POSITION_MANAGER_ABI = load_abi(os.path.join(os.path.dirname(__file__), 'uniswap_v3_position_manager_abi.json'))
    position_manager = web3.eth.contract(address=POSITION_MANAGER_ADDRESS, abi=POSITION_MANAGER_ABI)
    # Amounts (example values, adjust as needed)
    AMOUNT0 = int(0.001 * 10**token0_decimals)
    AMOUNT1 = int(2 * 10**token1_decimals)
    # Tick range
    TICK_LOWER = -887270
    TICK_UPPER = 887270
    mint_params = (
        token0,
        token1,
        FEE_TIER,
        TICK_LOWER,
        TICK_UPPER,
        AMOUNT0,
        AMOUNT1,
        0,
        0,
        client.account.address,
        int(time.time()) + 1200
    )
    logger.info('Adding liquidity...')
    try:
        gas_estimate = position_manager.functions.mint(mint_params).estimate_gas({
            'from': client.account.address
        })
    except Exception as e:
        logger.error(f'Gas estimation for mint failed: {e}')
        gas_estimate = 3000000
    mint_tx = position_manager.functions.mint(mint_params).build_transaction({
        'from': client.account.address,
        'nonce': web3.eth.get_transaction_count(client.account.address),
        'gas': gas_estimate,
        'gasPrice': web3.eth.gas_price
    })
    signed_mint = web3.eth.account.sign_transaction(mint_tx, PRIVATE_KEY)
    tx_hash = web3.eth.send_raw_transaction(signed_mint.rawTransaction)
    receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
    logger.info(f'Liquidity added: {receipt.transactionHash.hex()}')
    # Define Position Manager address before approval
    POSITION_MANAGER_ADDRESS = os.getenv('UNISWAP_V3_POSITION_MANAGER_ADDRESS', '0xc8D0296501A9995117806a978Fd581E2c7DfB18E')
    # Approve Position Manager to spend the new ERC20 token
    ERC20_ABI = [
        {"constant": False, "inputs": [
            {"name": "_spender", "type": "address"},
            {"name": "_value", "type": "uint256"}
        ], "name": "approve", "outputs": [{"name": "", "type": "bool"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"}
        ], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "type": "function"},
        {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"},
            {"name": "_spender", "type": "address"}
        ], "name": "allowance", "outputs": [{"name": "remaining", "type": "uint256"}], "type": "function"}
    ]
    erc20 = web3.eth.contract(address=token_address, abi=ERC20_ABI)
    max_uint256 = 2**256 - 1
    # Check allowance before approve
    current_allowance = erc20.functions.allowance(client.account.address, POSITION_MANAGER_ADDRESS).call()
    logger.info(f'Current ERC20 allowance: {current_allowance}')
    if current_allowance < max_uint256:
        current_allowance = erc20.functions.allowance(client.account.address, POSITION_MANAGER_ADDRESS).call()
        logger.info(f'Current ERC20 allowance: {current_allowance}')
        if current_allowance < max_uint256:
            approve_txn = erc20.functions.approve(POSITION_MANAGER_ADDRESS, max_uint256).build_transaction({
                'from': client.account.address,
                'nonce': web3.eth.get_transaction_count(client.account.address),
                'gas': 100000,
                'gasPrice': web3.to_wei('10', 'gwei')
            })
            signed_approve = web3.eth.account.sign_transaction(approve_txn, PRIVATE_KEY)
            approve_tx_hash = web3.eth.send_raw_transaction(signed_approve.rawTransaction)
            logger.info(f'Approve ERC20 tx: {approve_tx_hash.hex()}')
        else:
            logger.info('ERC20 allowance sufficient, skipping approve.')
    else:
        logger.info('ERC20 allowance sufficient, skipping approve.')
    if 'approve_tx_hash' in locals():
        approve_receipt = web3.eth.wait_for_transaction_receipt(approve_tx_hash)
        if approve_receipt.status == 0:
            logger.error('ERC20 approve transaction reverted! Stopping test.')
            exit(1)
    # Immediately use multicall after minting the token
    # Use USDT for pool and liquidity
    fee = 500  # 0.1%
    token0, token1 = (token_address, USDT_ADDRESS) if int(token_address, 16) < int(USDT_ADDRESS, 16) else (USDT_ADDRESS, token_address)
    POSITION_MANAGER_ADDRESS = os.getenv('UNISWAP_V3_POSITION_MANAGER_ADDRESS', '0xc8D0296501A9995117806a978Fd581E2c7DfB18E')
    POSITION_MANAGER_ABI = load_abi(os.path.join(os.path.dirname(__file__), 'uniswap_v3_position_manager_abi.json'))
    position_manager = web3.eth.contract(address=POSITION_MANAGER_ADDRESS, abi=POSITION_MANAGER_ABI)
    # Define pool contract instance
    POOL_ABI = load_abi(os.path.join(os.path.dirname(__file__), 'uniswap_v3_pool_abi.json'))
    pool_address = client.get_pool(token0, token1, fee)
    pool_contract = web3.eth.contract(address=pool_address, abi=POOL_ABI)
    price = 2000
    sqrt_price = price ** 0.5
    sqrt_price_x96 = int(sqrt_price * (2 ** 96))
    tick_lower = -887220
    tick_upper = 887220
    amount0_desired = int(0.1 * 10**18)
    amount1_desired = int(200 * 10**18)  # USDT on this chain has 18 decimals
    deadline = int(time.time()) + 600
    # Define mint_params for later use
    mint_params = {
        'token0': token0,
        'token1': token1,
        'fee': fee,
        'tickLower': tick_lower,
        'tickUpper': tick_upper,
        'amount0Desired': amount0_desired,
        'amount1Desired': amount1_desired,
        'amount0Min': 0,
        'amount1Min': 0,
        'recipient': client.account.address,
        'deadline': deadline
    }
    logger.info(f"Mint parameters: {mint_params}")
    # No ETH/WETH involved, so no value sent
    amount_usdt = amount1_desired if token1 == USDT_ADDRESS else (amount0_desired if token0 == USDT_ADDRESS else 0)
    # Extra logging for balances and approvals before mint
    # Log pool slot0, tickSpacing, and current tick
    slot0 = pool_contract.functions.slot0().call()
    tick_spacing = pool_contract.functions.tickSpacing().call()
    current_tick = slot0[1]
    logger.info(f"Pool slot0: {slot0}")
    logger.info(f"Pool tickSpacing: {tick_spacing}")
    logger.info(f"Pool current tick: {current_tick}")
    # Try a narrower tick range for minting
    tick_lower = current_tick - tick_spacing
    tick_upper = current_tick + tick_spacing
    logger.info(f"Narrow tick range for mint: tickLower={tick_lower}, tickUpper={tick_upper}")
    # Ensure erc20 contract uses ABI with allowance
    ERC20_ABI = [
        {"constant": False, "inputs": [
            {"name": "_spender", "type": "address"},
            {"name": "_value", "type": "uint256"}
        ], "name": "approve", "outputs": [{"name": "", "type": "bool"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"}
        ], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "type": "function"},
        {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"},
        {"constant": True, "inputs": [
            {"name": "_owner", "type": "address"},
            {"name": "_spender", "type": "address"}
        ], "name": "allowance", "outputs": [{"name": "remaining", "type": "uint256"}], "type": "function"}
    ]
    erc20 = web3.eth.contract(address=token_address, abi=ERC20_ABI)
    logger.info(f"Pre-mint: ERC20 balance: {erc20.functions.balanceOf(client.account.address).call()} USDT balance: {usdt_contract.functions.balanceOf(client.account.address).call()}")
    logger.info(f"Pre-mint: ERC20 approved: {erc20.functions.allowance(client.account.address, POSITION_MANAGER_ADDRESS).call()} USDT approved: {usdt_contract.functions.allowance(client.account.address, POSITION_MANAGER_ADDRESS).call()}")
    logger.info(f"Pre-mint: Pool liquidity: {pool_contract.functions.liquidity().call()}")
    try:
        mint_func = position_manager.functions.mint(mint_params)
        # Preflight simulation with eth_call to get revert reason
        try:
            logger.info("Simulating mint with eth_call to check for revert reason...")
            call_result = mint_func.call({
                'from': client.account.address,
                'value': 0
            })
            logger.info(f"eth_call simulation succeeded: {call_result}")
        except Exception as sim_e:
            logger.error(f"eth_call simulation of mint reverted: {sim_e}")
            # Try to get revert reason details if available
            if hasattr(sim_e, 'args') and sim_e.args:
                logger.error(f"Revert reason details: {sim_e.args}")
            logger.info("Retrying mint with smaller liquidity amounts...")
            mint_params['amount0Desired'] = int(1e15)
            mint_params['amount1Desired'] = int(1e18)  # USDT on this chain has 18 decimals
            logger.info(f"Retry mint parameters: {mint_params}")
            mint_func = position_manager.functions.mint(mint_params)
            try:
                call_result = mint_func.call({
                    'from': client.account.address,
                    'value': 0
                })
                logger.info(f"eth_call simulation with reduced amounts succeeded: {call_result}")
            except Exception as sim_e2:
                logger.error(f"eth_call simulation of mint with reduced amounts reverted: {sim_e2}")
                if hasattr(sim_e2, 'args') and sim_e2.args:
                    logger.error(f"Revert reason details: {sim_e2.args}")
                logger.error('Mint transaction cannot proceed. Stopping test.')
                exit(1)
        gas_estimate = mint_func.estimate_gas({
            'from': client.account.address,
            'value': 0
        })
        logger.info(f'Estimated gas for mint: {gas_estimate}')
        mint_txn = mint_func.build_transaction({
            'from': client.account.address,
            'nonce': web3.eth.get_transaction_count(client.account.address),
            'gas': gas_estimate + 100000,  # add buffer
            'gasPrice': web3.to_wei('10', 'gwei'),
            'value': 0
        })
        signed_mint = web3.eth.account.sign_transaction(mint_txn, PRIVATE_KEY)
        mint_tx_hash = web3.eth.send_raw_transaction(signed_mint.rawTransaction)
        logger.info(f'Mint liquidity position tx: {mint_tx_hash.hex()}')
        mint_receipt = web3.eth.wait_for_transaction_receipt(mint_tx_hash)
        logger.info(f'Liquidity position minted. Receipt: {mint_receipt}')
        if mint_receipt.status == 0:
            logger.error('Mint transaction reverted! Stopping test.')
            exit(1)
    except Exception as e:
        logger.error(f'Liquidity mint failed: {e}')
        if hasattr(e, 'args') and e.args:
            logger.error(f"Revert reason details: {e.args}")
        exit(1)

    # 4. Test swap: swap 0.001 ETH for the new token
    logger.info('Testing swap: swapping 0.001 ETH for the new token...')
    recipient = client.account.address
    amount_in = web3.to_wei(0.001, 'ether')
    amount_out_minimum = 0  # For test/demo only, set to 0 to accept any amount
    deadline = int(time.time()) + 600
    weth_address = client.router.functions.WETH9().call()
    try:
        # Prepare swap tx for gas estimation
        params = {
            'tokenIn': weth_address,
            'tokenOut': token_address,
            'fee': fee,
            'recipient': recipient,
            'deadline': deadline,
            'amountIn': amount_in,
            'amountOutMinimum': amount_out_minimum,
            'sqrtPriceLimitX96': 0
        }
        swap_func = client.router.functions.exactInputSingle(params)
        gas_estimate = swap_func.estimate_gas({
            'from': client.account.address,
            'value': 0
        })
        logger.info(f'Estimated gas for swap: {gas_estimate}')
        tx = swap_func.build_transaction({
            'from': client.account.address,
            'nonce': web3.eth.get_transaction_count(client.account.address),
            'gas': gas_estimate + 100000,  # add buffer
            'gasPrice': web3.to_wei('10', 'gwei'),
            'value': 0
        })
        signed = web3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        tx_hash = web3.eth.send_raw_transaction(signed.rawTransaction)
        logger.info(f'Swap tx hash: {tx_hash.hex()}')
    except Exception as e:
        logger.error(f'Swap failed: {e}')
        exit(1)
