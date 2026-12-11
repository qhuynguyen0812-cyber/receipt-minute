"""Value a finalized Solana balance change using timestamped public market data."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, getcontext
import json
from pathlib import Path
import sys
from time import time

import requests


getcontext().prec = 60
RPC = "https://api.mainnet-beta.solana.com"
CG = "https://api.coingecko.com/api/v3"
GT = "https://api.geckoterminal.com/api/v2"
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                  "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def address(value, size):
    if not value or len(value) > 90 or any(c not in ALPHABET for c in value):
        raise ValueError("Expected a base58 address or signature")
    number = 0
    for char in value:
        number = number * 58 + ALPHABET.index(char)
    zeros = len(value) - len(value.lstrip("1"))
    if zeros + (number.bit_length() + 7) // 8 != size:
        raise ValueError(f"Expected {size} bytes after base58 decoding")
    return value


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def fixed(value):
    return format(Decimal(value), "f")


def rpc(client, method, parameters):
    response = client.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method,
                                      "params": parameters}, timeout=20)
    response.raise_for_status()
    data = response.json()
    if "error" in data:
        raise ValueError(f"{method}: {data['error'].get('message', 'RPC error')}")
    return data["result"]


def read_url(client, url, params=None):
    response = client.get(url, params=params, timeout=15)
    response.raise_for_status()
    return response.json(parse_float=Decimal), response.url


def flow(tx, signature, owner, asset):
    meta = tx["meta"]
    if meta is None or meta["err"] is not None or tx["transaction"]["signatures"][0] != signature:
        raise ValueError("Expected the requested successful transaction")
    keys = tx["transaction"]["message"]["accountKeys"]
    wallet_indices = [i for i, key in enumerate(keys) if key["pubkey"] == owner]
    if asset == "SOL":
        if not wallet_indices:
            raise ValueError("The requested address has no native balance row in this receipt")
        rows = [{"index": i, "before_raw": meta["preBalances"][i], "after_raw": meta["postBalances"][i]}
                for i in wallet_indices]
        decimals = 9
    else:
        decimals_seen = set()
        accounts = {}
        for stage, field in (("preTokenBalances", "before_raw"), ("postTokenBalances", "after_raw")):
            if meta.get(stage) is None:
                raise ValueError(f"This receipt omits {stage}")
            for item in meta[stage]:
                if item["mint"] != asset:
                    continue
                if not item.get("owner"):
                    raise ValueError("An account for this mint has no owner metadata")
                if item["owner"] != owner:
                    continue
                if item.get("programId") not in TOKEN_PROGRAMS:
                    raise ValueError("Unverified token program")
                decimals_seen.add(item["uiTokenAmount"]["decimals"])
                index = item["accountIndex"]
                row = accounts.setdefault(index, {"index": index})
                if field in row:
                    raise ValueError("Duplicate token balance row")
                row[field] = int(item["uiTokenAmount"]["amount"])
        if not accounts:
            raise ValueError("No balance rows match this owner and mint in the transaction")
        if len(decimals_seen) != 1:
            raise ValueError("Inconsistent mint decimals")
        decimals = decimals_seen.pop()
        rows = [accounts[i] for i in sorted(accounts)]
    for row in rows:
        row["address"] = keys[row["index"]]["pubkey"]
        row.setdefault("before_raw", 0)
        row.setdefault("after_raw", 0)
    delta = sum(r["after_raw"] - r["before_raw"] for r in rows)
    return {"asset": asset, "owner": owner, "decimals": decimals, "delta_raw": str(delta),
            "delta": fixed(Decimal(delta).scaleb(-decimals)), "accounts": rows,
            "owner_in_account_keys": bool(wallet_indices),
            "owner_signed": any(keys[i]["signer"] for i in wallet_indices),
            "fee_payer": keys[0]["pubkey"], "network_fee_lamports": meta["fee"]}


def reference_quote(client, mint, at):
    if mint == WSOL:
        coin = "solana"
        mapping_url = f"{CG}/coins/solana"
    else:
        details, mapping_url = read_url(client, f"{CG}/coins/solana/contract/{mint}",
                                        {"localization": "false", "tickers": "false", "market_data": "false",
                                         "community_data": "false", "developer_data": "false"})
        if details.get("platforms", {}).get("solana") != mint:
            raise ValueError("CoinGecko returned a different Solana mint")
        coin = details["id"]
    chart, url = read_url(client, f"{CG}/coins/{coin}/market_chart/range",
                          {"vs_currency": "usd", "from": at-4*3600, "to": at+1})
    quotes = [(int(t), Decimal(p)) for t, p in chart["prices"] if int(t) <= at*1000 and p > 0]
    if not quotes:
        raise ValueError("No market observation at or before the transaction")
    stamp, price = max(quotes)
    age = at - stamp//1000
    if age > 4500:
        raise ValueError(f"Last reference price is stale ({age} seconds before receipt)")
    return {"coin_id": coin, "price": fixed(price), "quoted_at": utc(stamp/1000),
            "age_seconds": age, "mapping_url": mapping_url, "source": url}


def pool_candle(client, mint, at, chosen):
    base_url = f"{GT}/networks/solana"
    directory = None
    if chosen:
        data, _ = read_url(client, f"{base_url}/pools/{chosen}")
        pools = [data["data"]]
    else:
        data, directory = read_url(client, f"{base_url}/tokens/{mint}/pools")
        pools = sorted(data["data"], key=lambda p: Decimal(p["attributes"]["volume_usd"]["h24"] or 0),
                       reverse=True)
    minute = at//60*60
    if minute+60 > time():
        raise ValueError("The transaction minute is still open")
    for pool in pools:
        pair = [pool["relationships"][f"{side}_token"]["data"]["id"] for side in ("base","quote")]
        if "solana_"+mint not in pair:
            continue
        index = pair.index("solana_"+mint)
        if not chosen and pair[1-index] not in {"solana_"+m for m in (USDC,USDT,WSOL)}:
            continue
        pool_id = address(pool["attributes"]["address"], 32)
        if chosen and pool_id != chosen:
            raise ValueError("GeckoTerminal returned a different pool")
        side = ("base","quote")[index]
        candles, url = read_url(client, f"{base_url}/pools/{pool_id}/ohlcv/minute",
                                {"token":mint, "currency":"usd", "before_timestamp":minute+59, "limit":2})
        # OHLCV metadata describes the requested series. When pricing the
        # pool's quote token, the endpoint puts that mint in meta.base.
        series = candles.get("meta", {})
        if (series.get("base", {}).get("address") != mint or
                "solana_" + series.get("quote", {}).get("address", "") != pair[1-index]):
            raise ValueError("The candle series identifies a different asset")
        for stamp, opening, high, low, close, volume in candles["data"]["attributes"]["ohlcv_list"]:
            if int(stamp) == minute and volume > 0 and 0 < low <= min(opening,close) <= max(opening,close) <= high:
                return {"pool":pool_id, "name":pool["attributes"]["name"], "side":side,
                        "minute":utc(minute), "low":fixed(low), "high":fixed(high), "volume_usd":fixed(volume),
                        "source":url, "pool_directory":directory}
        # Automatic selection uses the top eligible venue only. A silent
        # fallback to a thin venue can turn a missing price into a false quote.
        raise ValueError("No traded candle in the receipt minute for the selected pool " + pool_id)
    raise ValueError("No qualifying pool for this mint")


def report(client, signature, owner, asset, pool):
    status = rpc(client, "getSignatureStatuses", [[signature], {"searchTransactionHistory":True}])["value"][0]
    if not status or status.get("confirmationStatus") != "finalized" or status["err"] is not None:
        raise ValueError("The transaction has no successful finalized status")
    tx = rpc(client, "getTransaction", [signature, {"maxSupportedTransactionVersion":1,
             "commitment":"finalized", "encoding":"jsonParsed"}])
    if not tx or tx["slot"] != status["slot"] or tx.get("blockTime") is None:
        raise ValueError("Missing transaction, slot mismatch or unavailable block time")
    change = flow(tx, signature, owner, asset)
    at = tx["blockTime"]
    result = {"signature":signature, "block_time":utc(at), "slot":tx["slot"], "commitment":"finalized",
              "explorer":"https://explorer.solana.com/tx/"+signature,"rpc":RPC,"read_at":utc(time()),
              "balance_change":change,"pricing":{}}
    delta = Decimal(change["delta"])
    if delta == 0:
        return result
    mint = WSOL if asset == "SOL" else asset
    for name, fn, args in (("reference",reference_quote,(mint,at)), ("candle",pool_candle,(mint,at,pool))):
        try:
            data = fn(client,*args)
        except requests.HTTPError as exc:
            response = exc.response
            if response is None:
                result["pricing"][name] = {"unavailable": str(exc)}
            else:
                result["pricing"][name] = {"unavailable": f"Source returned HTTP {response.status_code}",
                                           "source": response.url}
            continue
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            result["pricing"][name] = {"unavailable":str(exc)}
            continue
        if name == "reference":
            data["net_usd"] = fixed(delta*Decimal(data["price"]))
        else:
            values = sorted(delta*Decimal(data[k]) for k in ("low","high"))
            data["net_usd_low"],data["net_usd_high"] = map(fixed,values)
        result["pricing"][name] = data
    return result


def render(r):
    c = r["balance_change"]
    lines = ["# Solana receipt valuation", "", f"Net change: {c['delta']} ({c['asset']}).",
             f"Finalized slot {r['slot']} at {r['block_time']}.", "",
             f"Owner: {c['owner']}", f"Matching balance rows: {len(c['accounts'])}.",
             f"Owner listed in transaction keys: {c['owner_in_account_keys']}. Owner signed: {c['owner_signed']}.",
             f"Transaction fee: {c['network_fee_lamports']} lamports, paid by {c['fee_payer']}.", ""]
    if Decimal(c["delta"]) == 0:
        lines.append("Zero net change for this owner and asset. Valuation: $0.")
    else:
        ref = r["pricing"]["reference"]
        candle = r["pricing"]["candle"]
        if "net_usd" in ref:
            lines += [f"Reference value: ${ref['net_usd']} using ${ref['price']} per token.",
                      f"Observed {ref['age_seconds']} seconds before the receipt. [CoinGecko price series]({ref['source']})"]
        else:
            lines.append("Reference unavailable: "+ref["unavailable"])
        if "low" in candle:
            lines += ["", f"Pool range during the transaction minute: ${candle['net_usd_low']} to ${candle['net_usd_high']}.",
                      f"{candle['name']}, {candle['minute']}. Full-minute traded volume: ${candle['volume_usd']}.",
                      f"This retrospective range can include later trades in the same minute. [GeckoTerminal candle]({candle['source']})"]
        else:
            lines += ["", "Pool range unavailable: "+candle["unavailable"]]
    lines += ["","Balance changes alone do not establish income or the purpose of a transfer.",
              f"[Solana transaction]({r['explorer']}) · [Data provided by CoinGecko](https://www.coingecko.com/en/api)"]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("signature")
    parser.add_argument("owner")
    parser.add_argument("mint", help="SPL mint address or SOL for the native balance (includes fees and rent)")
    parser.add_argument("--pool",help="Solana pool address to use for the one-minute candle")
    parser.add_argument("--json",type=Path,help="Save the evidence, raw balance rows and source links")
    a = parser.parse_args()
    try:
        address(a.signature,64)
        address(a.owner,32)
        if a.mint != "SOL":
            address(a.mint,32)
        if a.pool:
            address(a.pool,32)
        with requests.Session() as client:
            r = report(client,a.signature,a.owner,a.mint,a.pool)
        if a.json:
            a.json.write_text(json.dumps(r,indent=2,ensure_ascii=True)+"\n",encoding="utf-8")
        print(render(r))
    except (ValueError,requests.RequestException,KeyError,OSError) as exc:
        sys.exit(f"Receipt unavailable: {exc}")


if __name__ == "__main__":
    main()
