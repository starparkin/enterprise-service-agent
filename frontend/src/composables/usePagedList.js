import { onMounted, reactive, ref } from 'vue'
import { getErrorMessage } from '@/api/http'

function cleanParams(params) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== '' && value !== null && value !== undefined),
  )
}

/**
 * 服务端分页列表的公共状态；用递增序号丢弃过期响应，避免快速筛选时旧结果覆盖新结果。
 */
export function usePagedList(fetcher, options = {}) {
  const {
    pageSize: initialPageSize = 20,
    initialFilters = () => ({}),
    immediate = true,
    errorFallback = '列表加载失败，请稍后重试',
  } = options

  const items = ref([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = ref(initialPageSize)
  const loading = ref(false)
  const error = ref('')
  const loaded = ref(false)
  const filters = reactive(initialFilters())
  let requestId = 0

  async function load() {
    const currentRequest = ++requestId
    loading.value = true
    error.value = ''
    try {
      const data = await fetcher(
        cleanParams({ page: page.value, page_size: pageSize.value, ...filters }),
      )
      if (currentRequest !== requestId) return
      items.value = Array.isArray(data) ? data : Array.isArray(data?.items) ? data.items : []
      total.value = Number(data?.total ?? items.value.length) || 0
      loaded.value = true
    } catch (err) {
      if (currentRequest !== requestId) return
      items.value = []
      total.value = 0
      error.value = getErrorMessage(err, errorFallback)
      loaded.value = true
    } finally {
      if (currentRequest === requestId) loading.value = false
    }
  }

  function search() {
    page.value = 1
    return load()
  }

  function reset() {
    Object.assign(filters, initialFilters())
    page.value = 1
    return load()
  }

  function changePage(nextPage) {
    page.value = nextPage
    return load()
  }

  function changePageSize(nextSize) {
    pageSize.value = nextSize
    page.value = 1
    return load()
  }

  function refresh() {
    return load()
  }

  if (immediate) onMounted(load)

  return {
    items,
    total,
    page,
    pageSize,
    loading,
    error,
    loaded,
    filters,
    load,
    search,
    reset,
    changePage,
    changePageSize,
    refresh,
  }
}
