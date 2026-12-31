<script setup>
import { localePath } from '../i18n/index.js'
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import api from '../api'
import { money } from '../money'

const d = ref({ referral_code: '', commission_rate: 0.1, commission_balance: 0,
  total_commission_earned: 0, downline_count: 0, records: [] })

const link = computed(() => location.origin + localePath('/login?ref=' + d.value.referral_code))

onMounted(async () => {
  try { d.value = (await api.get('/api/referral')).data } catch (e) {}
})
function copy() {
  navigator.clipboard && navigator.clipboard.writeText(link.value)
  ElMessage.success('已复制邀请链接')
}
</script>

<template>
  <el-card>
    <template #header><b>{{ $t("分销推广") }}</b></template>
    <p>{{ $t("我的邀请码：") }}<el-tag>{{ $t(d.referral_code) }}</el-tag></p>
    <p>{{ $t("邀请链接（对方注册即成你的下线）：") }}</p>
    <el-input v-model="link" readonly>
      <template #append><el-button @click="copy">{{ $t("复制") }}</el-button></template>
    </el-input>

    <div class="stat">
      <el-statistic :title="$t(&quot;下线人数&quot;)" :value="d.downline_count" />
      <el-statistic :title="$t(&quot;分销余额（不可提现）&quot;)" :value="d.commission_balance" :precision="2" prefix="¥" />
      <el-statistic :title="$t(&quot;累计佣金&quot;)" :value="d.total_commission_earned" :precision="2" prefix="¥" />
    </div>
    <p class="tip">{{ $t("下线每次充值成功，你得 ") }}{{ $t(Math.round(d.commission_rate * 100)) }}{{ $t("% 佣金（仅可抵扣消费）") }}</p>

    <el-table :data="d.records" stripe style="margin-top:8px">
      <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="created_at" :label="$t(&quot;时间&quot;)" width="170" />
      <el-table-column prop="from_username" :label="$t(&quot;下线&quot;)" width="140" />
      <el-table-column :label="$t(&quot;下线充值&quot;)" width="110" align="right">
        <template #default="{ row }">¥{{ $t(money(row.recharge_amount)) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;我的佣金&quot;)" width="110" align="right">
        <template #default="{ row }">¥{{ $t(money(row.amount)) }}</template>
      </el-table-column>
    </el-table>
  </el-card>
</template>

<style scoped>
.stat { display: flex; gap: 40px; margin: 18px 0 4px; flex-wrap: wrap; }
.tip { color: #888; }
</style>
