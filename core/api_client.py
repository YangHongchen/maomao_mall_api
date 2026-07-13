"""APIClient 工具类。

提供统一的HTTP客户端请求封装，支持代理配置和详细日志记录。
"""

import asyncio
import logging
import time
from typing import Any, Dict, Optional, Tuple, Union

import aiohttp
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class APIClient:
    """统一的API客户端，支持同步和异步请求，记录详细日志。"""

    def __init__(
        self,
        base_url: Optional[str] = None,
        proxy_url: Optional[str] = None,
        proxy_enabled: Optional[bool] = None,
        timeout: int = 30,
        headers: Optional[Dict[str, str]] = None,
    ):
        """
        初始化APIClient。
        
        :param base_url: 基础URL
        :param proxy_url: 代理地址
        :param proxy_enabled: 是否启用代理
        :param timeout: 请求超时时间（秒）
        :param headers: 默认请求头
        """
        self.base_url = base_url
        self.timeout = timeout
        self.headers = headers or {}
        
        # 代理配置优先级：参数 > 配置文件 > 默认值
        self.proxy_enabled = proxy_enabled if proxy_enabled is not None else getattr(settings, 'PROXY_ENABLED', False)
        self.proxy_url = proxy_url if proxy_url else getattr(settings, 'PROXY_URL', 'http://127.0.0.1:5555')
        
        # 初始化session
        self._session = None
        self._async_session = None

    @property
    def session(self) -> requests.Session:
        """获取同步session，延迟初始化。"""
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update(self.headers)
        return self._session

    async def get_async_session(self) -> aiohttp.ClientSession:
        """获取异步session，延迟初始化。"""
        if self._async_session is None:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            connector = aiohttp.TCPConnector(limit=100)
            
            session_args = {
                'timeout': timeout,
                'connector': connector,
                'headers': self.headers,
            }
            
            if self.proxy_enabled and self.proxy_url:
                session_args['connector'] = aiohttp.TCPConnector(
                    limit=100,
                    proxy=self.proxy_url
                )
            
            self._async_session = aiohttp.ClientSession(**session_args)
        return self._async_session

    def _get_proxy(self) -> Optional[Dict[str, str]]:
        """获取代理配置字典。"""
        if self.proxy_enabled and self.proxy_url:
            return {
                'http': self.proxy_url,
                'https': self.proxy_url,
            }
        return None

    def _log_request(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Any] = None,
        json_data: Optional[Dict[str, Any]] = None,
    ):
        """记录请求日志。"""
        log_data = {
            'method': method,
            'url': url,
            'headers': headers or {},
            'params': params or {},
        }
        
        if data is not None:
            log_data['data'] = str(data)[:2000] if isinstance(data, (str, bytes)) else str(data)[:500]
        if json_data is not None:
            log_data['json'] = json_data
        
        logger.info(f"API Request: {method} {url}")
        logger.debug(f"Request Details: {log_data}")

    def _log_response(
        self,
        status_code: int,
        response_time: float,
        headers: Optional[Dict[str, str]] = None,
        content: Optional[Any] = None,
        error: Optional[Exception] = None,
    ):
        """记录响应日志。"""
        log_data = {
            'status_code': status_code,
            'response_time': f"{response_time:.2f}ms",
            'headers': headers or {},
        }
        
        if error:
            log_data['error'] = str(error)
            logger.error(f"API Response Error: {status_code} - {error}")
            logger.debug(f"Response Details: {log_data}")
        else:
            if content is not None:
                if isinstance(content, dict):
                    log_data['content'] = content
                else:
                    log_data['content'] = str(content)[:2000]
            
            logger.info(f"API Response: {status_code} (time: {response_time:.2f}ms)")
            logger.debug(f"Response Details: {log_data}")

    def request(
        self,
        method: str,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Any] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[int] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """
        同步发送HTTP请求。
        
        :param method: HTTP方法 (GET, POST, PUT, DELETE等)
        :param url: 请求URL
        :param params: URL参数
        :param data: 表单数据
        :param json: JSON数据
        :param headers: 请求头
        :param timeout: 超时时间（覆盖默认值）
        :return: (状态码, 响应数据, 响应头)
        """
        full_url = f"{self.base_url}{url}" if self.base_url else url
        request_headers = {**self.headers, **(headers or {})}
        
        # 记录请求日志
        self._log_request(method, full_url, request_headers, params, data, json)
        
        start_time = time.time()
        status_code = 0
        response_data = {}
        response_headers = {}
        error = None
        
        try:
            response = self.session.request(
                method=method,
                url=full_url,
                params=params,
                data=data,
                json=json,
                headers=request_headers,
                timeout=timeout or self.timeout,
                proxies=self._get_proxy(),
                **kwargs,
            )
            
            status_code = response.status_code
            response_headers = dict(response.headers)
            
            try:
                response_data = response.json()
            except Exception:
                response_data = {'text': response.text[:2000]}
                
        except requests.exceptions.RequestException as e:
            error = e
            status_code = -1
            response_data = {'error': str(e)}
            
        finally:
            response_time = (time.time() - start_time) * 1000
            self._log_response(status_code, response_time, response_headers, response_data, error)
            
        return status_code, response_data, response_headers

    async def async_request(
        self,
        method: str,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Any] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[int] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """
        异步发送HTTP请求。
        
        :param method: HTTP方法 (GET, POST, PUT, DELETE等)
        :param url: 请求URL
        :param params: URL参数
        :param data: 表单数据
        :param json: JSON数据
        :param headers: 请求头
        :param timeout: 超时时间（覆盖默认值）
        :return: (状态码, 响应数据, 响应头)
        """
        full_url = f"{self.base_url}{url}" if self.base_url else url
        request_headers = {**self.headers, **(headers or {})}
        
        # 记录请求日志
        self._log_request(method, full_url, request_headers, params, data, json)
        
        start_time = time.time()
        status_code = 0
        response_data = {}
        response_headers = {}
        error = None
        
        try:
            session = await self.get_async_session()
            
            async with session.request(
                method=method,
                url=full_url,
                params=params,
                data=data,
                json=json,
                headers=request_headers,
                timeout=aiohttp.ClientTimeout(total=timeout or self.timeout),
                **kwargs,
            ) as response:
                
                status_code = response.status
                response_headers = dict(response.headers)
                
                try:
                    response_data = await response.json()
                except Exception:
                    text_content = await response.text()
                    response_data = {'text': text_content[:2000]}
                    
        except Exception as e:
            error = e
            status_code = -1
            response_data = {'error': str(e)}
            
        finally:
            response_time = (time.time() - start_time) * 1000
            self._log_response(status_code, response_time, response_headers, response_data, error)
            
        return status_code, response_data, response_headers

    # 便捷方法
    def get(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """发送GET请求。"""
        return self.request('GET', url, params=params, headers=headers, **kwargs)

    def post(
        self,
        url: str,
        data: Optional[Any] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """发送POST请求。"""
        return self.request('POST', url, data=data, json=json, headers=headers, **kwargs)

    def put(
        self,
        url: str,
        data: Optional[Any] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """发送PUT请求。"""
        return self.request('PUT', url, data=data, json=json, headers=headers, **kwargs)

    def delete(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """发送DELETE请求。"""
        return self.request('DELETE', url, params=params, headers=headers, **kwargs)

    async def async_get(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """异步发送GET请求。"""
        return await self.async_request('GET', url, params=params, headers=headers, **kwargs)

    async def async_post(
        self,
        url: str,
        data: Optional[Any] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        """异步发送POST请求。"""
        return await self.async_request('POST', url, data=data, json=json, headers=headers, **kwargs)

    async def close(self):
        """关闭异步session。"""
        if self._async_session:
            await self._async_session.close()
            self._async_session = None


# 创建全局默认APIClient实例
default_api_client = APIClient()


def get_api_client(
    base_url: Optional[str] = None,
    proxy_url: Optional[str] = None,
    proxy_enabled: Optional[bool] = None,
    **kwargs,
) -> APIClient:
    """
    获取APIClient实例。
    
    :param base_url: 基础URL
    :param proxy_url: 代理地址（覆盖配置）
    :param proxy_enabled: 是否启用代理（覆盖配置）
    :return: APIClient实例
    """
    return APIClient(
        base_url=base_url,
        proxy_url=proxy_url,
        proxy_enabled=proxy_enabled,
        **kwargs,
    )
